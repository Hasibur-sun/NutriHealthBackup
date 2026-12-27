import shutil
import tempfile
from datetime import date, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from .clients import (
    get_client_info,
    get_review_queue,
    get_weight_history,
    search_clients,
)
from ..shared.nutrition import get_daily_calories, get_day_summary, get_targets
from ..models import (
    CalorieLimit,
    Food,
    Guide,
    Meal,
    MealItem,
    MealPlan,
    MealPlanItem,
    Profile,
    Recipe,
    WeightEntry,
)
from ..shared.base import AccountTestCase, UploadTestCase

# Tests for clients, calorie limits, meal plans and recipes.


# Tests for the dietitian workspace: clients, meal logs and calorie limits.
class DietitianTests(AccountTestCase):

    # Two dietitians, each with one client.
    def setUp(self):
        self.dietitian = self.make_dietitian("d1@test.com", "approved").user
        self.other_dietitian = self.make_dietitian("d2@test.com", "approved").user
        self.my_client = self.make_client("mine@test.com", self.dietitian)
        self.other_client = self.make_client("other@test.com", self.other_dietitian)
        self.today = timezone.localdate()
        self.client.force_login(self.dietitian)

    # Create a finished user who is assigned to a dietitian.
    def make_client(self, email, dietitian):
        user = self.make_finished_user(email)
        user.profile.dietitian = dietitian
        user.profile.save()
        return user

    # Log one meal of 400 kcal.
    def make_meal(self, user, name="Rice bowl", eaten_at=None):
        food, created = Food.objects.get_or_create(
            name=name, defaults={
                "category": "grains", "serving": "1 bowl", "calories": 400,
                "protein": 10, "carbs": 70, "fat": 5,
            }
        )
        meal = Meal.objects.create(
            user=user, meal_type="lunch", eaten_at=eaten_at or timezone.now()
        )
        MealItem.objects.create(meal=meal, food=food, servings=1)

    # Send the calorie limit form.
    def send_limit(self, client, day, calories):
        return self.client.post(
            reverse("save_calorie_limit", args=[client.id]),
            {"limit-date": day, "limit-calories": calories},
        )

    def test_dietitian_sees_only_own_clients(self):
        self.assertContains(self.client.get(reverse("dietitian_dashboard")), "mine@test.com")
        response = self.client.get(reverse("clients"))
        self.assertContains(response, "mine@test.com")
        self.assertNotContains(response, "other@test.com")
        # The page of another dietitian's client cannot be opened by changing the URL.
        own = self.client.get(reverse("client_details", args=[self.my_client.id]))
        other = self.client.get(reverse("client_details", args=[self.other_client.id]))
        self.assertEqual(own.status_code, 200)
        self.assertEqual(other.status_code, 404)

    def test_limit_of_other_client_cannot_be_saved(self):
        response = self.send_limit(self.other_client, self.today, 1500)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(CalorieLimit.objects.count(), 0)

    def test_other_roles_cannot_use_the_workspace(self):
        urls = [
            reverse("dietitian_dashboard"), reverse("clients"),
            reverse("client_details", args=[self.my_client.id]),
        ]
        waiting = self.make_dietitian("wait@test.com", "pending").user
        admin = self.make_user("admin@test.com", "admin")
        for user in [self.my_client, waiting, admin]:
            self.client.force_login(user)
            for url in urls:
                self.assertEqual(self.client.get(url).status_code, 302)
            self.assertEqual(self.send_limit(self.my_client, self.today, 1500).status_code, 302)
        self.client.logout()
        for url in urls:
            self.assertIn(reverse("login"), self.client.get(url).url)
        self.assertEqual(CalorieLimit.objects.count(), 0)

    def test_search(self):
        self.my_client.first_name = "Nusrat"
        self.my_client.save()
        info = [get_client_info(self.my_client.profile)]
        self.assertEqual(len(search_clients(info, " nus ")), 1)
        self.assertEqual(len(search_clients(info, info[0]["number"])), 1)
        self.assertEqual(len(search_clients(info, "arif")), 0)
        response = self.client.get(reverse("clients") + "?q=arif")
        self.assertContains(response, "No clients match your search.")

    def test_meal_logs_by_date(self):
        yesterday = timezone.now() - timedelta(days=1)
        self.make_meal(self.my_client, "Rice bowl")
        self.make_meal(self.my_client, "Fish soup", yesterday)
        self.make_meal(self.other_client, "Secret cake")
        url = reverse("client_details", args=[self.my_client.id])
        response = self.client.get(url)
        self.assertContains(response, "Rice bowl")
        self.assertNotContains(response, "Fish soup")
        self.assertNotContains(response, "Secret cake")
        response = self.client.get(f"{url}?date={self.today - timedelta(days=1)}")
        self.assertContains(response, "Fish soup")
        self.assertContains(response, "400 kcal in total")
        self.assertEqual(self.client.get(url + "?date=wrong").context["day"], self.today)

    def test_limit_is_saved_replaced_and_seen_by_the_client(self):
        self.send_limit(self.my_client, self.today, 1500)
        response = self.send_limit(self.my_client, self.today, 1800)
        self.assertEqual(CalorieLimit.objects.get().calories, 1800)
        self.assertContains(self.client.get(response.url), "Recorded limit: 1,800 kcal")

        self.client.force_login(self.my_client)
        self.assertContains(
            self.client.get(reverse("overview")), "of 1,800 kcal dietitian limit"
        )
        self.assertContains(self.client.get(reverse("meals")), "Dietitian limit")
        # Another user still sees the calculated target.
        self.client.force_login(self.other_client)
        self.assertNotContains(self.client.get(reverse("overview")), "kcal dietitian limit</p>")

    def test_limit_changes_only_its_own_date(self):
        yesterday = self.today - timedelta(days=1)
        normal = get_targets(self.my_client.profile)["calories"]
        self.send_limit(self.my_client, yesterday, 1300)
        self.assertEqual(get_day_summary(self.my_client, self.today)["targets"]["calories"], normal)
        self.assertEqual(get_day_summary(self.my_client, yesterday)["targets"]["calories"], 1300)
        days = get_daily_calories(self.my_client)
        self.assertEqual([days[-2]["target"], days[-1]["target"]], [1300, normal])

    def test_bad_limits_are_not_saved(self):
        for day, calories in [
            (self.today, 0), (self.today, 10001), (self.today, "abc"),
            ("wrong", 1500), ("1990-01-01", 1500), ("", ""),
        ]:
            response = self.send_limit(self.my_client, day, calories)
            page = self.client.get(response.url)
            self.assertContains(page, 'data-state="error"')
        self.assertEqual(CalorieLimit.objects.count(), 0)

    def test_future_and_very_small_limits_work(self):
        tomorrow = self.today + timedelta(days=1)
        response = self.send_limit(self.my_client, tomorrow, 1700)
        self.assertIn(str(tomorrow), response.url)
        self.send_limit(self.my_client, self.today, 1)
        self.client.force_login(self.my_client)
        self.assertEqual(self.client.get(reverse("overview")).status_code, 200)

    def test_weight_history(self):
        self.assertIsNone(get_weight_history(self.my_client))
        # Try 1 to 6 weights: the chart shows at most 4, and all are inside it.
        for number, weight in enumerate([60, 80, 61.3, 55, 55.1, 90]):
            WeightEntry.objects.create(
                user=self.my_client, date=date(2026, 1, 1 + number * number), weight_kg=weight
            )
            history = get_weight_history(self.my_client)
            self.assertEqual(len(history["graph"]["points"]), min(number + 1, 4))
            axis = history["graph"]["axis"]
            shown = [float(point["entry"].weight_kg) for point in history["graph"]["points"]]
            self.assertTrue(axis[-1] <= min(shown) and max(shown) <= axis[0])
        self.assertEqual(history["change"], "+30.0 kg")

    def test_review_queue(self):
        clients = [get_client_info(self.my_client.profile)]
        self.assertEqual(get_review_queue(clients)[0]["reason"], "No calorie limit today")
        self.send_limit(self.my_client, self.today, 400)
        self.make_meal(self.my_client)
        self.assertEqual(get_review_queue(clients), [])
        self.send_limit(self.my_client, self.today, 399)
        self.assertEqual(get_review_queue(clients)[0]["reason"], "Over today's limit")

    def test_client_without_finished_profile(self):
        user = self.make_user("new@test.com", "user")
        Profile.objects.create(user=user, dietitian=self.dietitian)
        self.assertContains(self.client.get(reverse("clients")), "Not reported")
        response = self.client.get(reverse("client_details", args=[user.id]))
        self.assertEqual(response.status_code, 200)

    def test_only_admin_can_assign_an_approved_dietitian(self):
        user = self.make_user("new@test.com", "user")
        waiting = self.make_dietitian("wait@test.com", "pending").user
        url = reverse("assign_dietitian", args=[user.id])

        self.client.post(url, {"dietitian": self.dietitian.id})
        self.assertFalse(Profile.objects.filter(user=user).exists())

        self.client.force_login(self.make_user("admin@test.com", "admin"))
        self.client.post(url, {"dietitian": self.dietitian.id})
        self.assertEqual(Profile.objects.get(user=user).dietitian, self.dietitian)
        self.assertContains(self.client.get(reverse("admin_dashboard")), "new@test.com")
        # A waiting dietitian or a normal user cannot be assigned.
        for wrong in [waiting.id, self.my_client.id, "abc"]:
            self.client.post(url, {"dietitian": wrong})
            self.assertEqual(Profile.objects.get(user=user).dietitian, self.dietitian)
        # An empty choice means "Unassigned".
        self.client.post(url, {"dietitian": ""})
        self.assertIsNone(Profile.objects.get(user=user).dietitian)


# Tests for the 7-day meal plans.
class MealPlanTests(AccountTestCase):

    # One dietitian with one client, and another user without a dietitian.
    def setUp(self):
        self.dietitian = self.make_dietitian("d1@test.com", "approved").user
        self.my_client = self.make_finished_user("mine@test.com")
        self.my_client.profile.dietitian = self.dietitian
        self.my_client.profile.save()
        self.other_user = self.make_finished_user("other@test.com")
        self.today = timezone.localdate()
        self.oats = Recipe.objects.get(title="Berry oats with almond milk")
        self.curry = Recipe.objects.get(title="Chicken curry with rice")
        self.builder_url = reverse("plan_builder", args=[self.my_client.id])
        self.client.force_login(self.dietitian)

    # Send the plan form with oats for breakfast on the given days.
    def send_plan(self, action, start_date=None, days=range(1, 8), **extra):
        data = {"action": action, "start_date": start_date or self.today, "notes": "Drink water"}
        for day in days:
            data[f"d{day}-breakfast"] = [self.oats.id]
        data.update(extra)
        return self.client.post(self.builder_url, data)

    # Publish a plan directly in the database.
    def make_plan(self, client, start_date, status="published"):
        plan = MealPlan.objects.create(client=client, start_date=start_date, status=status)
        MealPlanItem.objects.create(
            plan=plan, day_number=1, meal_type="breakfast", recipe=self.oats
        )
        return plan

    def test_client_sees_published_plan(self):
        response = self.send_plan("publish", **{"d2-lunch": [self.curry.id]})
        self.assertContains(self.client.get(response.url), "Published")
        self.assertEqual(MealPlanItem.objects.count(), 8)

        self.client.force_login(self.my_client)
        page = self.client.get(reverse("meal_plans"))
        self.assertContains(page, "Berry oats with almond milk")
        self.assertContains(page, "Drink water")
        self.assertEqual(page.context["menu"]["calories"], 250)
        page = self.client.get(reverse("meal_plans") + "?day=2")
        self.assertEqual(page.context["menu"]["calories"], 560)
        # (250 * 7 + 310) / 7 is about 294.
        self.assertEqual(page.context["average_calories"], 294)

    def test_draft_is_hidden_from_the_client(self):
        self.send_plan("draft", days=[1])
        plan = MealPlan.objects.get()
        self.assertEqual(plan.status, "draft")
        self.client.force_login(self.my_client)
        page = self.client.get(reverse("meal_plans"))
        self.assertIsNone(page.context["plan"])
        self.assertContains(page, "No plan yet")
        page = self.client.get(reverse("meal_plans") + f"?plan={plan.id}")
        self.assertEqual(page.status_code, 404)

    def test_publishing_needs_all_seven_days(self):
        page = self.send_plan("publish", days=[1, 2, 4, 5, 6, 7])
        self.assertContains(page, "Empty: day 3.")
        # The ticked recipes stay ticked.
        self.assertEqual(page.context["days"][0]["meals"][0]["chosen"], [self.oats.id])
        self.assertEqual(MealPlan.objects.count(), 0)

    def test_saving_again_changes_the_same_plan(self):
        self.send_plan("draft", days=[1])
        plan = MealPlan.objects.get()
        # Without the plan id, the existing plan is not replaced.
        page = self.send_plan("publish")
        self.assertContains(page, "already has a plan")
        self.send_plan("publish", plan_id=plan.id)
        plan.refresh_from_db()
        self.assertEqual(plan.status, "published")
        self.assertEqual(plan.mealplanitem_set.count(), 7)

    def test_start_date_of_a_saved_plan_cannot_change(self):
        self.send_plan("publish")
        plan = MealPlan.objects.get()
        next_week = self.today + timedelta(days=7)
        page = self.send_plan("publish", next_week, plan_id=plan.id)
        self.assertContains(page, "The start date of a saved plan cannot be changed.")
        self.assertEqual(MealPlan.objects.get().start_date, self.today)
        # A new plan for next week starts from an empty page for that date.
        page = self.client.get(self.builder_url, {"start": next_week})
        self.assertEqual(page.context["plan_id"], "")
        self.send_plan("publish", next_week, plan_id="")
        self.assertEqual(MealPlan.objects.count(), 2)

    def test_bad_plans_are_not_saved(self):
        for start_date in ["", "wrong", "1990-01-01", "9999-12-31"]:
            page = self.send_plan("draft", start_date or " ")
            self.assertTrue(page.context["errors"])
        self.assertEqual(MealPlan.objects.count(), 0)
        # A curry is not a breakfast, and recipe 9999 does not exist.
        self.send_plan("draft", days=[], **{"d1-breakfast": [self.curry.id, 9999, "abc"]})
        self.assertEqual(MealPlanItem.objects.count(), 0)

    def test_permissions(self):
        plan = self.make_plan(self.other_user, self.today)
        other_url = reverse("plan_builder", args=[self.other_user.id])
        self.assertEqual(self.client.get(other_url).status_code, 404)
        self.assertEqual(self.client.post(other_url, {"action": "draft"}).status_code, 404)
        for name in ["meal_plans", "recipes_guides"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 302)

        self.client.force_login(self.my_client)
        page = self.client.get(reverse("meal_plans") + f"?plan={plan.id}")
        self.assertEqual(page.status_code, 404)
        for url in [self.builder_url, reverse("dietitian_meal_plans"), reverse("resources")]:
            self.assertEqual(self.client.get(url).status_code, 302)
        self.send_plan("publish")
        self.assertEqual(MealPlan.objects.count(), 1)

        self.client.logout()
        for name in ["meal_plans", "recipes_guides", "dietitian_meal_plans", "resources"]:
            self.assertIn(reverse("login"), self.client.get(reverse(name)).url)

    def test_current_plan_and_other_plans(self):
        old = self.make_plan(self.my_client, self.today - timedelta(days=7))
        first = self.make_plan(self.my_client, self.today - timedelta(days=6))
        newer = self.make_plan(self.my_client, self.today - timedelta(days=1))
        coming = self.make_plan(self.my_client, self.today + timedelta(days=3))
        self.client.force_login(self.my_client)
        page = self.client.get(reverse("meal_plans"))
        self.assertEqual(page.context["plan"], newer)
        self.assertEqual(page.context["day"]["number"], 2)
        rows = [(row["plan"], row["label"]) for row in page.context["other_plans"]]
        self.assertEqual(
            rows, [(coming, "Upcoming"), (first, "Archived"), (old, "Completed")]
        )
        # When no plan is running, the next one is shown.
        first.delete()
        newer.delete()
        page = self.client.get(reverse("meal_plans"))
        self.assertEqual(page.context["plan"], coming)

    def test_strange_addresses_do_not_crash(self):
        self.client.force_login(self.my_client)
        for query in ["?day=9", "?day=x", "?plan=x", "?recipes=x", "?recipes=quick"]:
            self.assertEqual(self.client.get(reverse("meal_plans") + query).status_code, 200)
        self.client.force_login(self.dietitian)
        self.assertEqual(self.client.get(self.builder_url + "?start=x&saved=yes").status_code, 200)

    def test_dietitian_pages_show_the_plan_status(self):
        page = self.client.get(reverse("clients"))
        self.assertContains(page, "Pending Plan")
        self.assertEqual(page.context["plan_count"], 0)
        self.send_plan("draft", days=[1])
        page = self.client.get(reverse("dietitian_meal_plans"))
        self.assertEqual([page.context["draft_count"], page.context["published_count"]], [1, 0])
        self.send_plan("publish", plan_id=MealPlan.objects.get().id)
        page = self.client.get(reverse("dietitian_meal_plans"))
        self.assertEqual([page.context["draft_count"], page.context["published_count"]], [0, 1])
        self.assertEqual(self.client.get(reverse("dietitian_dashboard")).context["plan_percent"], 100)
        self.assertNotContains(self.client.get(reverse("clients")), "Pending Plan\n")


# Uploaded test photos go to this folder, which is deleted after the tests.
TEST_MEDIA = tempfile.mkdtemp()


# Tests for the recipes.
@override_settings(MEDIA_ROOT=TEST_MEDIA)
class RecipeTests(AccountTestCase):

    # Create a dietitian and a user.
    def setUp(self):
        self.dietitian = self.make_dietitian("d1@test.com", "approved").user
        self.user = self.make_finished_user("user@test.com")
        self.client.force_login(self.dietitian)

    # Delete the uploaded test photos.
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEST_MEDIA, ignore_errors=True)

    # Send the recipe form.
    def send_recipe(self, file_name="soup.png", file_data=b"\x89PNG\r\n\x1a\n1234567", **changes):
        data = {
            "title": "Tomato soup", "category": "lunch", "ingredients": "Tomatoes: 4\nBasil",
            "instructions": "Cook the tomatoes.\n\nAdd the basil.", "serving": '1 "big" bowl',
            "calories": 150, "allergens": "None known",
            "photo": SimpleUploadedFile(file_name, file_data), **changes,
        }
        return self.client.post(reverse("resources"), data)

    def test_new_recipe_is_shown_to_users_and_in_the_builder(self):
        response = self.send_recipe()
        self.assertContains(self.client.get(response.url), "Recipe Uploaded")
        recipe = Recipe.objects.get(title="Tomato soup")
        self.assertEqual(recipe.dietitian, self.dietitian)
        self.assertEqual(recipe.serving, "1 big bowl")
        self.assertEqual(recipe.get_steps(), ["Cook the tomatoes.", "Add the basil."])
        self.assertEqual(recipe.get_summary(), "Tomatoes, Basil")

        self.user.profile.dietitian = self.dietitian
        self.user.profile.save()
        page = self.client.get(reverse("plan_builder", args=[self.user.id]))
        self.assertContains(page, recipe.photo.url)

        self.client.force_login(self.user)
        for name in ["recipes_guides", "meal_plans"]:
            page = self.client.get(reverse(name))
            self.assertContains(page, "Tomato soup")
            self.assertContains(page, "None known")

    def test_bad_recipes_are_not_saved(self):
        count = Recipe.objects.count()
        bad_changes = [
            {"title": ""}, {"category": "party"}, {"calories": -5}, {"calories": "many"},
            {"serving": '""'}, {"photo": ""},
            {"file_name": "page.html"}, {"file_data": b"<script>alert(1)</script>"},
        ]
        for changes in bad_changes:
            self.assertContains(self.send_recipe(**changes), "Recipe Not Saved")
        self.assertEqual(Recipe.objects.count(), count)

    def test_users_cannot_add_recipes(self):
        self.client.force_login(self.user)
        self.assertEqual(self.send_recipe().status_code, 302)
        self.assertFalse(Recipe.objects.filter(title="Tomato soup").exists())

    def test_recipe_text_is_escaped(self):
        self.send_recipe(title="<b>Bold</b>")
        self.client.force_login(self.user)
        self.assertNotContains(self.client.get(reverse("recipes_guides")), "<b>Bold</b>")

    def test_filters(self):
        self.client.force_login(self.user)
        url = reverse("meal_plans") + "?recipes="
        for recipe in self.client.get(url + "breakfast").context["recipes"]:
            self.assertEqual(recipe.category, "breakfast")
        for recipe in self.client.get(url + "vegetarian").context["recipes"]:
            self.assertTrue(recipe.is_vegetarian)
        quick = self.client.get(url + "quick").context["recipes"]
        self.assertTrue(quick)
        for recipe in quick:
            self.assertLessEqual(recipe.get_total_minutes(), 15)


# Tests for the PDF guides.
class GuideTests(UploadTestCase):

    # Log in a dietitian.
    def setUp(self):
        super().setUp()
        self.dietitian = self.make_dietitian("d1@test.com", "approved").user
        self.user = self.make_finished_user("user@test.com")
        self.client.force_login(self.dietitian)

    # Send the guide form.
    def send_guide(self, name="guide.pdf", data=b"%PDF-1.4 test", **changes):
        form = {"title": "Iron foods", "description": "Foods with iron.", "file": SimpleUploadedFile(name, data)}
        return self.client.post(reverse("add_guide"), {**form, **changes})

    def test_new_guide_is_shown_to_users(self):
        page = self.client.get(self.send_guide().url)
        self.assertContains(page, "Guide Uploaded")
        self.assertEqual(page.context["guide_count"], 3)
        guide = Guide.objects.get()
        self.assertEqual(guide.dietitian, self.dietitian)
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("recipes_guides")), "Iron foods")
        response = self.client.get(reverse("guide_file", args=[guide.id]))
        self.assertEqual(b"".join(response.streaming_content), b"%PDF-1.4 test")
        self.assertEqual(response["X-Frame-Options"], "SAMEORIGIN")
        self.client.logout()
        self.assertEqual(self.client.get(reverse("guide_file", args=[guide.id])).status_code, 302)

    def test_wrong_guides_and_other_roles(self):
        for changes in [
            {"title": ""}, {"description": ""}, {"file": ""}, {"name": "a.html"}, {"data": b"<script>"},
        ]:
            self.assertContains(self.send_guide(**changes), "Guide Not Saved")
        self.client.force_login(self.user)
        self.assertEqual(self.send_guide().status_code, 302)
        self.assertEqual(Guide.objects.count(), 0)
