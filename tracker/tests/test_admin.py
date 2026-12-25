from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from ..helpers.reports import get_report
from ..models import Food, Meal, MealItem, User
from .base import AccountTestCase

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
            reverse("delete_food", args=[self.rice.id]),
        ]
        users, foods = User.objects.count(), Food.objects.count()
        for account in [self.user, self.dietitian, None]:
            self.client.logout()
            if account:
                self.client.force_login(account)
            self.assertEqual(self.client.get(reverse("admin_dashboard")).status_code, 302)
            for url in posts:
                self.assertEqual(self.client.post(url, {"action": "remove"}).status_code, 302)
            self.send_user()
            self.send_food()
        self.assertEqual([User.objects.count(), Food.objects.count()], [users, foods])
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)
