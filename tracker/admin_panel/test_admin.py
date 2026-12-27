from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from .reports import get_report
from ..models import Food, Meal, MealItem, User
from ..shared.base import AccountTestCase

# Tests for the admin page.


# Tests for the admin page.
class AdminTests(AccountTestCase):

    # One admin, one user and one approved dietitian.
    def setUp(self):
        self.admin = self.make_user("admin@test.com", "admin")
        self.user = self.make_finished_user("user@test.com")
        self.dietitian = self.make_dietitian("d1@test.com", "approved").user
        self.rice = Food.objects.get(name="Steamed white rice")
        self.client.force_login(self.admin)

    # Send the "Add User" form.
    def send_user(self, **changes):
        data = {"full_name": "New Person", "email": "New@Test.com", "goal": "", "dietitian": ""}
        return self.client.post(reverse("add_user"), {**data, **changes})

    # Send the "Add Food Item" form.
    def send_food(self, **changes):
        data = {
            "name": "Mango", "category": "produce", "serving": "1 cup",
            "calories": 99, "protein": "1.4", "carbs": "24.7", "fat": "0.6",
        }
        return self.client.post(reverse("add_food"), {**data, **changes})

    # Log one serving of rice (130 kcal), some days ago.
    def log_rice(self, days_ago=0):
        eaten_at = timezone.now() - timedelta(days=days_ago)
        meal = Meal.objects.create(user=self.user, meal_type="lunch", eaten_at=eaten_at)
        MealItem.objects.create(meal=meal, food=self.rice, servings=1)

    def test_add_user_with_temporary_password(self):
        self.send_user(goal="maintain", dietitian=self.dietitian.id, role="admin")
        user = User.objects.get(email="new@test.com")
        self.assertEqual([user.role, user.is_staff], ["user", False])
        self.assertEqual(user.profile.primary_goal, "maintain")
        self.assertEqual(user.profile.dietitian, self.dietitian)
        # The password is shown one time, and it works.
        page = self.client.get(reverse("admin_dashboard"))
        text = [str(message) for message in page.context["messages"]][0]
        password = text.split("Temporary password: ")[1].split()[0]
        self.assertNotContains(self.client.get(reverse("admin_dashboard")), password)
        self.client.logout()
        self.assertRedirects(self.send_login("new@test.com", password), reverse("profile_step_1"))

    def test_bad_users_are_not_added(self):
        for changes in [
            {"full_name": ""}, {"email": "wrong"}, {"email": "USER@test.com"},
            {"goal": "fly"}, {"dietitian": self.user.id},
        ]:
            page = self.send_user(**changes)
            self.assertTrue(page.context["user_form"].errors)
            self.assertContains(page, 'role="alert"')
        self.assertEqual(User.objects.count(), 3)

    def test_remove_and_restore_user(self):
        self.user.profile.dietitian = self.dietitian
        self.user.profile.save()
        self.log_rice()
        url = reverse("change_user_status", args=[self.user.id])
        self.client.post(url, {"action": "remove"})
        self.assertContains(self.client.get(reverse("admin_dashboard")), "Restore")
        self.assertEqual(Meal.objects.count(), 1)

        # The user cannot log in, and the dietitian does not see the client.
        self.client.logout()
        self.assertEqual(self.send_login("user@test.com").status_code, 200)
        self.client.force_login(self.dietitian)
        self.assertNotContains(self.client.get(reverse("clients")), "user@test.com")
        page = self.client.get(reverse("client_details", args=[self.user.id]))
        self.assertEqual(page.status_code, 404)

        self.client.force_login(self.admin)
        self.client.post(url, {"action": "restore"})
        self.client.logout()
        self.assertRedirects(self.send_login("user@test.com"), reverse("overview"))

    def test_removed_user_is_logged_out(self):
        self.client.force_login(self.user)
        User.objects.filter(id=self.user.id).update(is_active=False)
        self.assertIn(reverse("login"), self.client.get(reverse("overview")).url)

    def test_admin_cannot_remove_an_admin_or_dietitian_here(self):
        for account in [self.admin, self.dietitian]:
            url = reverse("change_user_status", args=[account.id])
            self.assertEqual(self.client.post(url, {"action": "remove"}).status_code, 404)

    def test_add_and_delete_food(self):
        self.send_food(category="Produce")
        food = Food.objects.get(name="Mango")
        self.assertEqual([food.category, food.calories], ["produce", 99])
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("meals")), "Mango")
        self.client.force_login(self.admin)
        self.client.post(reverse("delete_food", args=[food.id]))
        self.assertFalse(Food.objects.filter(name="Mango").exists())

    def test_used_food_is_not_deleted(self):
        self.log_rice()
        self.client.post(reverse("delete_food", args=[self.rice.id]))
        self.assertTrue(Food.objects.filter(id=self.rice.id).exists())
        self.assertContains(self.client.get(reverse("admin_dashboard")), "cannot be deleted")

    def test_bad_foods_are_not_added(self):
        count = Food.objects.count()
        for changes in [
            {"name": ""}, {"name": "BANANA"}, {"category": "sweets"}, {"calories": -1},
            {"calories": "many"}, {"protein": -1}, {"fat": 5000}, {"carbs": "NaN"},
        ]:
            page = self.send_food(**changes)
            self.assertTrue(page.context["food_form"].errors, changes)
        self.assertEqual(Food.objects.count(), count)

    def test_food_with_empty_inputs(self):
        empty = {"category": "", "serving": "", "calories": "", "protein": "", "carbs": "", "fat": ""}
        self.assertRedirects(self.send_food(**empty), reverse("admin_dashboard") + "#food")
        food = Food.objects.get(name="Mango")
        self.assertEqual([food.category, food.serving], ["", "1 serving"])
        self.assertEqual([food.calories, food.protein, food.carbs, food.fat], [0, 0, 0, 0])
        self.assertEqual(self.client.get(reverse("admin_dashboard")).status_code, 200)
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse("meals")), "Mango")

    def test_edit_food(self):
        url = reverse("edit_food", args=[self.rice.id])
        page = self.client.get(url)
        self.assertContains(page, "Edit Food Item")
        self.assertContains(page, 'value="Steamed white rice"')
        self.assertContains(page, 'value="Grains"')
        # The food keeps its own name, and only the sent values change.
        data = {
            "name": "Steamed white rice", "category": "Grains", "serving": "1 bowl",
            "calories": 200, "protein": "4.5", "carbs": "", "fat": "0.4",
        }
        self.assertRedirects(self.client.post(url, data), reverse("admin_dashboard") + "#food")
        image = self.rice.image
        self.rice.refresh_from_db()
        self.assertEqual([self.rice.calories, self.rice.serving, self.rice.carbs], [200, "1 bowl", 0])
        self.assertEqual(self.rice.image, image)
        # Mistakes are shown and not saved.
        for changes in [{"name": "banana"}, {"name": ""}, {"calories": -1}, {"category": "sweets"}]:
            page = self.client.post(url, {**data, **changes})
            self.assertContains(page, 'role="alert"')
        self.rice.refresh_from_db()
        self.assertEqual([self.rice.name, self.rice.calories], ["Steamed white rice", 200])
        self.assertEqual(self.client.get(reverse("edit_food", args=[9999])).status_code, 404)

    def test_dietitian_profiles(self):
        waiting = self.make_dietitian("wait@test.com", "pending")
        waiting.specialty, waiting.experience_years = "Sports", 4
        waiting.institution = "Dhaka University"
        waiting.save()
        self.user.profile.dietitian = self.dietitian
        self.user.profile.save()
        page = self.client.get(reverse("admin_dashboard"))
        self.assertContains(page, "View Profile", count=2)
        self.assertContains(page, "Medical college or university: Dhaka University")
        self.assertContains(page, "Experience: 4 years")
        self.assertContains(page, "Assigned users: 1")
        self.assertEqual(list(page.context["approved_people"]), [self.dietitian])

    def test_dietitian_list_shows_the_specialty(self):
        profile = self.dietitian.dietitianprofile
        profile.specialty, profile.experience_years = "Child nutrition", 5
        profile.save()
        self.user.profile.dietitian = self.dietitian
        self.user.profile.save()
        page = self.client.get(reverse("admin_dashboard"))
        # Once in the "Add User" form and once in the row of the user.
        self.assertContains(page, '<optgroup label="Child nutrition | 5 yrs experience">', count=2)
        self.assertContains(page, 'title="Child nutrition"', count=1)

    def test_remove_and_restore_dietitian(self):
        self.user.profile.dietitian = self.dietitian
        self.user.profile.save()
        url = reverse("change_dietitian_status", args=[self.dietitian.id])
        page = self.client.post(url, {"action": "remove"}, follow=True)
        self.assertContains(page, "Users without a dietitian now: 1.")
        self.assertContains(page, "Restore")
        self.assertEqual([page.context["approved_count"], len(page.context["approved_dietitians"])], [0, 0])
        self.user.profile.refresh_from_db()
        self.assertIsNone(self.user.profile.dietitian)

        # A removed dietitian cannot be assigned and cannot log in.
        assign = reverse("assign_dietitian", args=[self.user.id])
        self.client.post(assign, {"dietitian": self.dietitian.id})
        self.user.profile.refresh_from_db()
        self.assertIsNone(self.user.profile.dietitian)
        self.client.logout()
        self.assertEqual(self.send_login("d1@test.com").status_code, 200)

        self.client.force_login(self.admin)
        self.client.post(url, {"action": "restore"})
        self.client.logout()
        self.assertRedirects(self.send_login("d1@test.com"), reverse("dietitian_dashboard"))

    def test_only_approved_dietitians_can_be_removed(self):
        waiting = self.make_dietitian("wait@test.com", "pending").user
        for account in [self.admin, self.user, waiting]:
            url = reverse("change_dietitian_status", args=[account.id])
            self.assertEqual(self.client.post(url, {"action": "remove"}).status_code, 404)

    def test_foods_of_users_are_not_on_the_admin_page(self):
        food = Food.objects.create(
            name="Khichuri", owner=self.user, serving="1 bowl", calories=300, protein=9, carbs=50, fat=5
        )
        self.assertNotContains(self.client.get(reverse("admin_dashboard")), "Khichuri")
        for name in ["edit_food", "delete_food"]:
            self.assertEqual(self.client.post(reverse(name, args=[food.id])).status_code, 404)
        # The admin can still add a food with the same name for everybody.
        self.send_food(name="Khichuri")
        self.assertTrue(Food.objects.filter(name="Khichuri", owner=None).exists())

    def test_download_report(self):
        for days_ago in range(4):
            self.log_rice(days_ago)
        User.objects.filter(id=self.user.id).update(first_name="=1+1")
        url = reverse("download_report")
        response = self.client.get(url + "?period=week&type=regular")
        self.assertIn("report-week-regular.csv", response["Content-Disposition"])
        lines = response.content.decode("utf-8-sig").splitlines()
        self.assertEqual(lines[0], "User,Email,Assigned Dietitian,Period,User Type,Avg. Calories")
        self.assertEqual(lines[1:], ["'=1+1,user@test.com,Unassigned,Week,Regular,130"])
        response = self.client.get(url + "?period=week&type=irregular")
        self.assertEqual(len(response.content.decode().splitlines()), 1)
        # A user without a profile is also in the report.
        self.make_user("new@test.com", "user")
        self.assertContains(self.client.get(url + "?type=irregular"), "new@test.com")

    def test_search(self):
        waiting = self.make_dietitian("wait@test.com", "pending")
        waiting.specialty = "Sports"
        waiting.save()
        page = self.client.get(reverse("admin_dashboard") + "?q=wait")
        self.assertEqual([len(page.context["waiting"]), len(page.context["users"])], [1, 0])
        self.assertEqual(page.context["user_count"], 1)
        page = self.client.get(reverse("admin_dashboard") + "?q=RICE")
        self.assertEqual(list(page.context["foods"]), [self.rice])

    def test_report(self):
        for days_ago in range(3):
            self.log_rice(days_ago)
        self.assertEqual(get_report("week", "regular"), [])
        self.log_rice(3)
        self.log_rice(3)
        # 5 x 130 kcal on 4 days.
        self.assertEqual(get_report("week", "regular")[0]["average"], 162)
        self.assertEqual(get_report("month", "irregular")[0]["average"], 162)
        page = self.client.get(reverse("admin_dashboard") + "?period=month&type=irregular")
        self.assertContains(page, "162 kcal/day")
        self.assertEqual(self.client.get(reverse("admin_dashboard") + "?period=x").status_code, 200)

    def test_only_admins_can_use_the_admin_page(self):
        posts = [
            reverse("add_user"), reverse("add_food"),
            reverse("change_user_status", args=[self.user.id]),
            reverse("change_dietitian_status", args=[self.dietitian.id]),
            reverse("edit_food", args=[self.rice.id]),
            reverse("delete_food", args=[self.rice.id]),
        ]
        users, foods = User.objects.count(), Food.objects.count()
        for account in [self.user, self.dietitian, None]:
            self.client.logout()
            if account:
                self.client.force_login(account)
            for page in ["admin_dashboard", "download_report"]:
                self.assertEqual(self.client.get(reverse(page)).status_code, 302)
            for url in posts:
                self.assertEqual(self.client.post(url, {"action": "remove"}).status_code, 302)
            self.send_user()
            self.send_food()
        self.assertEqual([User.objects.count(), Food.objects.count()], [users, foods])
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)
