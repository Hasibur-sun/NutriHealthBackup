from datetime import date, datetime, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from .habits import get_sleep_summary, get_water_summary, get_weight_summary
from ..models import (
    CalorieLimit,
    Food,
    MealPlan,
    Notification,
    Profile,
    Recipe,
    SleepEntry,
    WaterEntry,
    WeightEntry,
)
from ..shared.base import AccountTestCase, UploadTestCase

# Tests for the health pages of a user.


# Tests for saving and showing water, sleep and weight by date.
class HabitTests(AccountTestCase):

    def test_user_can_only_delete_own_water(self):
        user = self.make_finished_user("water1@test.com")
        other = self.make_finished_user("water2@test.com")
        day = timezone.localdate() - timedelta(days=3)
        drunk_at = timezone.make_aware(datetime(day.year, day.month, day.day, 9, 0))
        own = WaterEntry.objects.create(user=user, amount_ml=250, drunk_at=drunk_at)
        foreign = WaterEntry.objects.create(user=other, amount_ml=300, drunk_at=drunk_at)
        self.client.force_login(user)
        address = reverse("delete_water", args=[own.id])
        page = self.client.get(reverse("habits"), {"date": day})
        self.assertContains(page, address)
        self.assertContains(page, "Delete this entry?")
        # Opening the address does not delete anything.
        self.assertEqual(self.client.get(address).status_code, 405)
        response = self.client.post(reverse("delete_water", args=[foreign.id]))
        self.assertEqual(response.status_code, 404)
        response = self.client.post(address)
        self.assertRedirects(response, f"{reverse('habits')}?date={day}#hydration")
        self.assertEqual(list(WaterEntry.objects.all()), [foreign])

    # Log in a finished user before each test.
    def setUp(self):
        self.user = self.make_finished_user("u@example.com")
        self.client.force_login(self.user)
        self.today = timezone.localdate()
        self.yesterday = self.today - timedelta(days=1)

    # Send one of the habit forms and return the habits page after it.
    def send(self, url_name, **data):
        return self.client.post(reverse(url_name), data, follow=True)

    def test_water_is_saved_on_the_chosen_day(self):
        self.send("add_water", amount_ml="250", time="00:00", day=str(self.today))
        self.send("add_water", amount_ml="500", day=str(self.today))
        self.send("add_water", amount_ml="2500", time="23:50", day=str(self.yesterday))
        water = get_water_summary(self.user, self.today)
        self.assertEqual(water["total"], 750)
        self.assertEqual(water["litres"], "0.75")
        self.assertEqual(water["percent"], 30)
        self.assertEqual(water["week"], [False] * 5 + [True, False])
        page = self.client.get(reverse("habits"), {"date": str(self.yesterday)})
        self.assertContains(page, "11:50 PM")
        self.assertNotContains(page, "12:00 AM")

    def test_sleep_passes_midnight_and_is_replaced(self):
        self.send("save_sleep", bedtime="22:40", wake_time="06:00", day=str(self.today))
        page = self.client.get(reverse("habits"))
        self.assertContains(page, "7h 20m")
        self.assertContains(page, "On target")
        self.send("save_sleep", bedtime="00:30", wake_time="08:35", day=str(self.today))
        self.assertEqual(SleepEntry.objects.get().get_minutes(), 485)
        self.assertEqual(get_sleep_summary(self.user, self.today)["last_night"]["status"], "Goal reached")
        self.assertIsNone(get_sleep_summary(self.user, self.yesterday)["last_night"])

    def test_sleep_goal(self):
        self.send("save_sleep_goal", sleep_goal_hours="7")
        self.assertContains(self.client.get(reverse("habits")), "GOAL: 7 HOURS")

    def test_weight_by_date_and_change(self):
        self.send("save_weight", weight_kg="60.5", date=str(self.yesterday))
        self.send("save_weight", weight_kg="60.0", date=str(self.today))
        self.send("save_weight", weight_kg="59.8", date=str(self.today))
        self.assertEqual(WeightEntry.objects.count(), 2)
        self.assertEqual(get_weight_summary(self.user, self.today)["change"], "−0.7 kg")
        self.assertEqual(str(get_weight_summary(self.user, self.yesterday)["latest"].weight_kg), "60.5")
        # An older weight must not replace the newest one in the profile.
        self.send("save_weight", weight_kg="70", date=str(self.today - timedelta(days=5)))
        self.assertEqual(str(Profile.objects.get().weight_kg), "59.8")

    def test_weight_chart_stays_inside_the_picture(self):
        for days_ago, weight in enumerate(["60", "95.5", "61.2", "300"]):
            WeightEntry.objects.create(
                user=self.user, weight_kg=weight, date=self.today - timedelta(days=days_ago)
            )
        points = get_weight_summary(self.user, self.today)["chart"]["points"]
        self.assertEqual([point["x"] for point in points], [362, 460, 558, 656])
        for point in points:
            self.assertTrue(30 <= point["y"] <= 195)

    def test_bad_entries_are_not_saved(self):
        tomorrow = str(self.today + timedelta(days=1))
        bad_entries = [
            ("add_water", {"amount_ml": "0"}),
            ("add_water", {"amount_ml": "5001"}),
            ("add_water", {"amount_ml": "abc"}),
            ("add_water", {"amount_ml": "250", "time": "23:59"}),
            ("save_sleep", {"bedtime": "22:00", "wake_time": "22:00"}),
            ("save_sleep", {"bedtime": "25:00", "wake_time": "06:00"}),
            ("save_sleep_goal", {"sleep_goal_hours": "0"}),
            ("save_weight", {"weight_kg": "0", "date": str(self.today)}),
            ("save_weight", {"weight_kg": "19", "date": str(self.today)}),
            ("save_weight", {"weight_kg": "60", "date": tomorrow}),
            ("save_weight", {"weight_kg": "60", "date": "0001-01-01"}),
        ]
        for url_name, data in bad_entries:
            self.assertContains(self.send(url_name, **data), "Not saved")
        self.assertFalse(WaterEntry.objects.exists() or SleepEntry.objects.exists())
        self.assertFalse(WeightEntry.objects.exists())
        self.assertEqual(Profile.objects.get().sleep_goal_hours, 8)

    def test_wrong_dates_show_today(self):
        for text in ["abc", "2026-02-31", "0001-01-01", "9999-12-31", ""]:
            page = self.client.get(reverse("habits"), {"date": text})
            self.assertContains(page, "· TODAY ·")

    def test_users_only_see_their_own_habits(self):
        other = self.make_finished_user("other@example.com")
        WaterEntry.objects.create(user=other, amount_ml=777, drunk_at=timezone.now())
        WeightEntry.objects.create(user=other, weight_kg=99, date=self.today)
        page = self.client.get(reverse("habits"))
        self.assertNotContains(page, "777")
        self.assertNotContains(page, "99.0")

    def test_other_roles_cannot_use_habits(self):
        self.client.force_login(self.make_user("a@example.com", "admin"))
        self.assertRedirects(self.client.get(reverse("habits")), reverse("admin_dashboard"))
        for url_name in ["add_water", "save_sleep", "save_sleep_goal", "save_weight"]:
            self.assertEqual(self.client.get(reverse(url_name)).status_code, 405)
            self.assertRedirects(self.client.post(reverse(url_name)), reverse("admin_dashboard"))

    def test_overview_shows_habits(self):
        self.send("add_water", amount_ml="2500")
        self.send("save_sleep", bedtime="23:00", wake_time="06:00")
        page = self.client.get(reverse("overview"))
        self.assertContains(page, "7h 00m")
        self.assertContains(page, "2 <small>/ 3</small>")


# Tests for the notifications of the users.
class NotificationTests(AccountTestCase):

    # A user with a dietitian, and another user.
    def setUp(self):
        self.dietitian = self.make_dietitian("d@test.com", "approved").user
        self.dietitian.first_name = "Dana"
        self.dietitian.save()
        self.user = self.make_finished_user("u@test.com")
        self.user.profile.dietitian = self.dietitian
        self.user.profile.save()
        self.other_user = self.make_finished_user("other@test.com")
        self.food = Food.objects.create(
            name="Test cake", category="grains", serving="1 slice", calories=1000,
            protein=1, carbs=1, fat=1,
        )

    # Return the texts of the user's notifications, oldest first.
    def get_texts(self, user):
        return list(Notification.objects.filter(user=user).order_by("id").values_list("text", flat=True))

    # Log a meal with some servings of 1,000 kcal.
    def log_meal(self, servings):
        self.client.force_login(self.user)
        self.client.post(reverse("meals"), {"meal_type": "lunch", f"food_{self.food.id}": servings})

    # Set today's calorie limit as the dietitian.
    def set_limit(self, calories, day=None):
        self.client.force_login(self.dietitian)
        self.client.post(
            reverse("save_calorie_limit", args=[self.user.id]),
            {"limit-date": day or timezone.localdate(), "limit-calories": calories},
        )

    # Save a full 7-day plan as the dietitian. The action is "draft" or "publish".
    def send_plan(self, action):
        recipe = Recipe.objects.filter(category="lunch").first()
        data = {"start_date": timezone.localdate(), "action": action}
        for day in range(1, 8):
            data[f"d{day}-lunch"] = recipe.id
        plan = MealPlan.objects.first()
        data["plan_id"] = plan.id if plan else ""
        self.client.force_login(self.dietitian)
        self.client.post(reverse("plan_builder", args=[self.user.id]), data)

    def test_message_makes_a_notification_for_the_user(self):
        self.client.force_login(self.dietitian)
        self.client.post(reverse("send_message", args=[self.user.id]), {"text": "Hello"})
        notification = Notification.objects.get()
        self.assertEqual(notification.user, self.user)
        self.assertEqual(notification.text, "Dana sent you a message.")
        self.assertEqual(notification.link, reverse("client_messages"))
        # An empty message is not sent, so it makes no notification.
        self.client.post(reverse("send_message", args=[self.user.id]), {"text": ""})
        # Dietitians see the unread number instead.
        self.client.force_login(self.user)
        self.client.post(reverse("send_message", args=[self.dietitian.id]), {"text": "Hi"})
        self.assertEqual(Notification.objects.count(), 1)

    def test_only_a_published_plan_makes_a_notification(self):
        self.send_plan("draft")
        self.assertEqual(self.get_texts(self.user), [])
        self.send_plan("publish")
        self.assertEqual(self.get_texts(self.user), ["Dana published a meal plan for you."])
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(Notification.objects.get().link).status_code, 200)

    def test_going_over_the_limit_is_told_once_per_day(self):
        self.set_limit(1500)
        self.log_meal(1)
        self.assertEqual(self.get_texts(self.user), [])
        self.log_meal(1)
        text = "You went over your calorie limit of 1,500 kcal."
        self.assertEqual(self.get_texts(self.user), [text])
        self.log_meal(1)
        self.assertEqual(len(self.get_texts(self.user)), 1)
        # On a new day, the user is told again.
        Notification.objects.update(created_at=timezone.now() - timedelta(days=1))
        self.log_meal(1)
        self.assertEqual(len(self.get_texts(self.user)), 2)
        self.assertEqual(self.get_texts(self.other_user), [])

    def test_calculated_target_is_used_without_a_dietitian_limit(self):
        self.log_meal(9)
        self.assertEqual(len(self.get_texts(self.user)), 1)

    def test_lower_limit_can_put_the_user_over_it(self):
        self.log_meal(1)
        # A limit for another day changes nothing today.
        self.set_limit(500, timezone.localdate() + timedelta(days=1))
        self.assertEqual(self.get_texts(self.user), [])
        self.set_limit(500)
        self.assertEqual(len(self.get_texts(self.user)), 1)

    def test_limit_works_for_a_client_without_a_finished_profile(self):
        self.user.profile.height_cm = None
        self.user.profile.save()
        self.set_limit(500)
        self.assertEqual(CalorieLimit.objects.count(), 1)

    def test_popover_shows_the_newest_five_of_this_user(self):
        for number in range(1, 7):
            Notification.objects.create(user=self.user, text=f"Note {number}.", link="/overview/")
        Notification.objects.create(user=self.other_user, text="Secret.", link="/overview/")
        self.client.force_login(self.user)
        for page in ["overview", "meals", "habits", "meal_plans", "my_dietitian",
                     "client_messages", "recipes_guides", "user_profile"]:
            response = self.client.get(reverse(page))
            shown = [notification.text for notification in response.context["notifications"]]
            self.assertEqual(shown, ["Note 6.", "Note 5.", "Note 4.", "Note 3.", "Note 2."])
            self.assertContains(response, "6 new notifications")
            self.assertContains(response, "has-notifications")
            self.assertNotContains(response, "Secret.")

    def test_page_without_notifications(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("overview"))
        self.assertContains(response, "No notifications yet")
        self.assertNotContains(response, "has-notifications")

    def test_opening_marks_only_the_own_shown_notifications(self):
        first = Notification.objects.create(user=self.user, text="First", link="/overview/")
        other = Notification.objects.create(user=self.other_user, text="Other", link="/overview/")
        # This one arrives after the page was loaded, so the user has not seen it.
        newer = Notification.objects.create(user=self.user, text="Newer", link="/overview/")
        self.client.force_login(self.user)
        address = reverse("mark_notifications_read")
        self.assertEqual(self.client.post(address, {"last_id": other.id}).status_code, 204)
        read = Notification.objects.filter(is_read=True)
        self.assertEqual(list(read), [first])
        self.assertEqual(self.client.post(address, {"last_id": "abc"}).status_code, 204)
        # Opening the address without POST, or without login, changes nothing.
        self.assertEqual(self.client.get(address).status_code, 405)
        self.client.logout()
        self.assertIn(reverse("login"), self.client.post(address, {"last_id": newer.id}).url)
        self.assertEqual(Notification.objects.filter(is_read=True).count(), 1)

    def test_pages_have_no_made_up_names(self):
        self.client.force_login(self.user)
        for page in ["overview", "meals", "habits", "meal_plans", "my_dietitian",
                     "client_messages", "recipes_guides", "user_profile"]:
            response = self.client.get(reverse(page))
            for name in ["Sarah", "Marcus", "Elena", "Julian", "Alex Morgan"]:
                self.assertNotContains(response, name)


# Tests for the "My dietitian" page.
class MyDietitianTests(AccountTestCase):

    # A user, and two approved dietitians.
    def setUp(self):
        self.user = self.make_finished_user("u@test.com")
        self.first = self.make_named_dietitian("Sarah Ahmed", "Clinical nutrition", 8)
        self.second = self.make_named_dietitian("Marcus Vance", "Sports nutrition", 10)
        self.client.force_login(self.user)

    # Create an approved dietitian with a name, specialty and experience.
    def make_named_dietitian(self, name, specialty, years, status="approved"):
        first_name, last_name = name.split()
        profile = self.make_dietitian(f"{first_name}@test.com".lower(), status)
        profile.specialty = specialty
        profile.experience_years = years
        profile.save()
        profile.user.first_name = first_name
        profile.user.last_name = last_name
        profile.user.save()
        return profile

    # Assign a dietitian to the user.
    def assign(self, dietitian_profile):
        self.user.profile.dietitian = dietitian_profile.user
        self.user.profile.save()

    def test_user_without_dietitian_sees_a_message(self):
        response = self.client.get(reverse("my_dietitian"))
        self.assertContains(response, "No dietitian yet")
        self.assertNotContains(response, "Message dietitian")

    def test_page_shows_the_assigned_dietitian(self):
        self.assign(self.first)
        response = self.client.get(reverse("my_dietitian"))
        self.assertEqual(response.context["assigned"], self.first)
        self.assertContains(response, "<h3>Sarah Ahmed</h3>", html=True)
        self.assertContains(response, "8 years&#x27; experience")
        self.assertNotContains(response, "No dietitian yet")
        # The assigned dietitian is not repeated in the directory.
        self.assertEqual(list(response.context["dietitians"]), [self.second])

    def test_directory_only_shows_approved_dietitians_without_emails(self):
        self.make_named_dietitian("Wanda Waiting", "Clinical nutrition", 1, "pending")
        response = self.client.get(reverse("my_dietitian"))
        self.assertNotContains(response, "Wanda")
        self.assertNotContains(response, "marcus@test.com")

    def test_directory_search_filter_and_sort(self):
        for query, expected in [
            ({"q": "marcus"}, [self.second]),
            ({"q": "clinical"}, [self.first]),
            ({"specialty": "Sports nutrition"}, [self.second]),
            ({"sort": "experience"}, [self.second, self.first]),
            ({"q": "nobody"}, []),
        ]:
            response = self.client.get(reverse("my_dietitian"), query)
            self.assertEqual(list(response.context["dietitians"]), expected)

    def test_view_profile_link_on_the_messages_page(self):
        self.assign(self.first)
        link = reverse("my_dietitian") + "#assigned-profile"
        self.assertContains(
            self.client.get(reverse("client_messages")), f'<a href="{link}">View profile</a>', html=True
        )

    def test_other_roles_cannot_open_the_page(self):
        self.client.force_login(self.first.user)
        self.assertRedirects(
            self.client.get(reverse("my_dietitian")), reverse("dietitian_dashboard")
        )
        self.client.logout()
        self.assertIn(reverse("login"), self.client.get(reverse("my_dietitian")).url)


# Tests for the user's own profile page.
class UserProfileTests(AccountTestCase):

    def setUp(self):
        self.user = self.make_finished_user("u@test.com")
        self.client.force_login(self.user)

    # Send the "Personal details" form.
    def send_personal(self, **changes):
        data = {"full_name": "Alex Morgan", "email": "Alex@Test.com", "date_of_birth": "1994-06-18"}
        data.update(changes)
        return self.client.post(reverse("save_personal_details"), data, follow=True)

    # Send the "Health profile" form.
    def send_health(self, **changes):
        data = {
            "height_cm": "170", "weight_kg": "55", "activity_level": "high",
            "primary_goal": "lose-weight", "dietary_notes": "No nuts",
        }
        data.update(changes)
        return self.client.post(reverse("save_health_profile"), data, follow=True)

    def test_personal_details_are_saved(self):
        response = self.send_personal()
        self.assertContains(response, "Your personal details are saved.")
        self.user.refresh_from_db()
        self.assertEqual(self.user.get_full_name(), "Alex Morgan")
        self.assertEqual(self.user.profile.date_of_birth, date(1994, 6, 18))
        # The new email works for the next login.
        self.client.logout()
        self.assertRedirects(self.send_login("alex@test.com"), reverse("overview"))

    def test_email_of_another_account_is_refused(self):
        self.make_user("taken@test.com", "user")
        response = self.send_personal(email="TAKEN@test.com")
        self.assertContains(response, "An account with this email already exists.")
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "u@test.com")
        # Keeping the own email is fine.
        self.assertContains(self.send_personal(email="u@test.com"), "are saved.")

    def test_wrong_personal_details_are_refused(self):
        tomorrow = timezone.localdate() + timedelta(days=2)
        for changes in [{"full_name": ""}, {"email": "abc"}, {"date_of_birth": tomorrow}]:
            self.assertContains(self.send_personal(**changes), "Not saved")
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "u@test.com")

    def test_role_cannot_be_changed_with_the_profile_form(self):
        self.send_personal(role="admin", is_superuser="on")
        self.user.refresh_from_db()
        self.assertEqual(self.user.role, "user")
        self.assertFalse(self.user.is_superuser)

    def test_health_profile_is_saved(self):
        self.assertContains(self.send_health(), "Your health profile is saved.")
        profile = Profile.objects.get(user=self.user)
        self.assertEqual((profile.height_cm, profile.activity_level), (170, "high"))
        self.assertEqual((profile.primary_goal, profile.dietary_notes), ("lose-weight", "No nuts"))
        # The weight is the same as before, so there is no new weight entry.
        self.assertEqual(WeightEntry.objects.count(), 0)

    def test_new_weight_is_added_to_the_weight_history(self):
        self.send_health(weight_kg="60.5")
        entry = WeightEntry.objects.get(user=self.user)
        self.assertEqual((entry.date, float(entry.weight_kg)), (timezone.localdate(), 60.5))

    def test_wrong_health_values_are_refused(self):
        for changes in [{"height_cm": ""}, {"weight_kg": "0"}, {"activity_level": "x"}]:
            self.assertContains(self.send_health(**changes), "Not saved")
        self.assertEqual(Profile.objects.get(user=self.user).height_cm, 160)

    def test_preferences_are_saved(self):
        self.client.post(reverse("save_preferences"), {"units": "metric", "remind_meals": "on"})
        profile = Profile.objects.get(user=self.user)
        self.assertEqual(
            (profile.remind_water, profile.remind_meals, profile.remind_appointments),
            (False, True, False),
        )
        response = self.client.post(reverse("save_preferences"), {"units": "imperial"})
        self.assertContains(response, "Only metric units")

    def test_dietitian_sees_the_dietary_notes(self):
        dietitian = self.make_dietitian("d@test.com", "approved").user
        self.user.profile.dietitian = dietitian
        self.user.profile.save()
        self.send_health()
        self.client.force_login(dietitian)
        response = self.client.get(reverse("client_details", args=[self.user.id]))
        self.assertContains(response, "No nuts")

    def test_other_roles_have_no_profile_page(self):
        admin = self.make_user("a@test.com", "admin")
        self.client.force_login(admin)
        self.assertRedirects(self.client.get(reverse("user_profile")), reverse("admin_dashboard"))
        for page in ["save_personal_details", "save_health_profile", "save_preferences"]:
            self.assertRedirects(self.client.post(reverse(page)), reverse("admin_dashboard"))


# Tests for the profile photo.
class PhotoTests(UploadTestCase):

    # A user with a dietitian.
    def setUp(self):
        super().setUp()
        self.user = self.make_finished_user("u@test.com")
        self.dietitian = self.make_dietitian("d1@test.com", "approved").user
        self.user.profile.dietitian = self.dietitian
        self.user.profile.save()
        self.url = reverse("profile_photo", args=[self.user.id])
        self.client.force_login(self.user)

    # Send the photo form.
    def send_photo(self, name="me.png", data=b"\x89PNG\r\n\x1a\n1234567"):
        return self.client.post(reverse("save_photo"), {"photo": SimpleUploadedFile(name, data)})

    def test_photo_is_shown_to_the_user_and_the_dietitian(self):
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertRedirects(self.send_photo(), reverse("user_profile"))
        self.assertContains(self.client.get(reverse("overview")), self.url)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.client.force_login(self.dietitian)
        for page in [
            reverse("clients"), reverse("client_details", args=[self.user.id]),
            reverse("dietitian_meal_plans"), reverse("plan_builder", args=[self.user.id]),
            reverse("dietitian_conversation", args=[self.user.id]),
        ]:
            self.assertContains(self.client.get(page), self.url)
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_nobody_else_can_open_the_photo(self):
        self.send_photo()
        for person in [
            self.make_finished_user("o@test.com"), self.make_user("a@test.com", "admin"),
            self.make_dietitian("d2@test.com", "approved").user,
        ]:
            self.client.force_login(person)
            self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_wrong_photos_are_not_saved_and_a_new_photo_replaces_the_old_one(self):
        for name, data in [("a.svg", b"<svg>"), ("a.png", b"<script>")]:
            self.assertContains(self.send_photo(name, data), "Not saved")
        self.send_photo("first.png")
        old_photo = Profile.objects.get(user=self.user).photo
        self.send_photo("second.png")
        self.assertFalse(old_photo.storage.exists(old_photo.name))
        self.assertIn("second", Profile.objects.get(user=self.user).photo.name)


# Tests for asking for a dietitian.
class SelectDietitianTests(AccountTestCase):

    def test_user_asks_and_admin_assigns(self):
        user = self.make_finished_user("u@test.com")
        dietitian = self.make_dietitian("d1@test.com", "approved").user
        url = reverse("select_dietitian", args=[dietitian.id])
        self.client.force_login(user)
        self.assertContains(self.client.get(reverse("my_dietitian")), "Select dietitian</button>")
        page = self.client.post(url, follow=True)
        self.assertContains(page, "You asked for d1@test.com")
        self.assertContains(page, "disabled>Requested")
        profile = Profile.objects.get(user=user)
        self.assertEqual([profile.dietitian, profile.requested_dietitian], [None, dietitian])

        self.client.force_login(self.make_user("a@test.com", "admin"))
        self.assertContains(self.client.get(reverse("admin_dashboard")), "Requested: d1@test.com")
        self.client.post(reverse("assign_dietitian", args=[user.id]), {"dietitian": dietitian.id})
        profile.refresh_from_db()
        self.assertEqual([profile.dietitian, profile.requested_dietitian], [dietitian, None])

    def test_only_approved_active_dietitians_can_be_asked(self):
        user = self.make_finished_user("u@test.com")
        waiting = self.make_dietitian("wait@test.com", "pending").user
        removed = self.make_dietitian("gone@test.com", "approved").user
        removed.is_active = False
        removed.save()
        self.client.force_login(user)
        for person in [waiting, removed, user]:
            url = reverse("select_dietitian", args=[person.id])
            self.assertEqual(self.client.post(url).status_code, 404)
        self.assertIsNone(Profile.objects.get(user=user).requested_dietitian)
