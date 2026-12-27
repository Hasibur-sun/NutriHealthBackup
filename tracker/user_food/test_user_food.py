from datetime import date, datetime, timedelta

from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape

from ..shared.nutrition import get_daily_calories, get_day_summary, get_targets
from .search import PAGES
from ..models import (
    FavoriteFood,
    Food,
    Meal,
    MealItem,
    MealPlan,
    MealPlanItem,
    Message,
    Recipe,
    SleepEntry,
    WaterEntry,
    WeightEntry,
)
from ..shared.base import AccountTestCase

# Tests for the food pages of a user.


# Tests for adding, viewing, editing and deleting meals, and for the totals.
class MealTests(AccountTestCase):

    # Log in a finished user and find two foods before each test.
    def setUp(self):
        self.user = self.make_finished_user("u@example.com")
        self.client.force_login(self.user)
        self.rice = Food.objects.get(name="Steamed white rice")
        self.egg = Food.objects.get(name="Boiled egg")

    # Save a meal directly in the database.
    def make_meal(self, user, food, servings, eaten_at=None):
        meal = Meal.objects.create(
            user=user, meal_type="lunch", eaten_at=eaten_at or timezone.now()
        )
        MealItem.objects.create(meal=meal, food=food, servings=servings)
        return meal

    def test_add_meal_and_see_totals(self):
        response = self.client.post(reverse("meals"), {
            "meal_type": "dinner", f"food_{self.rice.id}": "2", f"food_{self.egg.id}": "1",
        })
        self.assertRedirects(response, reverse("meals") + "#logged-meals", fetch_redirect_response=False)
        self.assertEqual(Meal.objects.get().user, self.user)

        summary = get_day_summary(self.user, timezone.localdate())
        self.assertEqual(summary["totals"]["calories"], 130 * 2 + 78)
        self.assertEqual(str(summary["totals"]["protein"]), "11.7")
        self.assertContains(self.client.get(reverse("meals")), "Steamed white rice, Boiled egg")
        self.assertContains(self.client.get(reverse("overview")), 'data-calorie-consumed="338"')

    def test_bad_meals_are_not_saved(self):
        food = f"food_{self.rice.id}"
        bad_forms = [
            {"meal_type": "lunch"},
            {"meal_type": "brunch", food: "1"},
            {"meal_type": "lunch", food: "0"},
            {"meal_type": "lunch", food: "-1"},
            {"meal_type": "lunch", food: "100"},
            {"meal_type": "lunch", food: "abc"},
            {"meal_type": "lunch", "food_9999": "1"},
        ]
        for data in bad_forms:
            response = self.client.post(reverse("meals"), data, follow=True)
            self.assertContains(response, "Not saved")
        self.assertContains(self.client.post(reverse("meals"), bad_forms[0], follow=True), "Choose at least one food")
        self.assertEqual(Meal.objects.count(), 0)

    def test_edit_meal(self):
        meal = self.make_meal(self.user, self.rice, 1)
        old_time = meal.eaten_at
        url = reverse("edit_meal", args=[meal.id])
        self.assertContains(self.client.get(url), f'{{"{self.rice.id}": 1}}')

        # An edit without foods must not empty the meal.
        self.client.post(url, {"meal_type": "snack"})
        self.assertEqual(meal.mealitem_set.count(), 1)

        self.client.post(url, {"meal_type": "snack", f"food_{self.egg.id}": "3"})
        meal.refresh_from_db()
        self.assertEqual(meal.meal_type, "snack")
        self.assertEqual(meal.eaten_at, old_time)
        self.assertEqual(meal.mealitem_set.get().food, self.egg)
        self.assertEqual(Meal.objects.count(), 1)

    def test_delete_meal(self):
        meal = self.make_meal(self.user, self.rice, 1)
        url = reverse("delete_meal", args=[meal.id])
        self.assertEqual(self.client.get(url).status_code, 405)
        self.client.post(url)
        self.assertEqual(Meal.objects.count(), 0)

    def test_users_only_reach_their_own_meals(self):
        other = self.make_finished_user("other@example.com")
        meal = self.make_meal(other, self.rice, 5)
        edit_url = reverse("edit_meal", args=[meal.id])
        self.assertEqual(self.client.get(edit_url).status_code, 404)
        data = {"meal_type": "snack", f"food_{self.egg.id}": "1"}
        self.assertEqual(self.client.post(edit_url, data).status_code, 404)
        self.assertEqual(self.client.post(reverse("delete_meal", args=[meal.id])).status_code, 404)
        self.assertNotContains(self.client.get(reverse("meals")), "5 servings")
        self.assertEqual(get_day_summary(self.user, timezone.localdate())["totals"]["calories"], 0)

    def test_other_roles_cannot_open_meals(self):
        self.client.force_login(self.make_user("a@example.com", "admin"))
        self.assertRedirects(self.client.get(reverse("meals")), reverse("admin_dashboard"))
        self.client.logout()
        self.assertRedirects(self.client.get(reverse("meals")), reverse("login") + "?next=/meals/")

    def test_daily_calories_use_local_days(self):
        today = timezone.localdate()
        # 00:30 today in Dhaka is still yesterday in UTC.
        early = timezone.make_aware(datetime(today.year, today.month, today.day, 0, 30))
        self.make_meal(self.user, self.rice, 1, early)
        self.make_meal(self.user, self.egg, 1, early - timedelta(days=1))
        self.make_meal(self.user, self.egg, 1, early - timedelta(days=40))
        days = get_daily_calories(self.user)
        self.assertEqual(len(days), 30)
        self.assertEqual([days[-1]["date"], days[-1]["calories"]], [str(today), 130])
        self.assertEqual(days[-2]["calories"], 78)
        self.assertEqual(sum(day["calories"] for day in days), 208)

    def test_targets_formula(self):
        profile = self.user.profile
        profile.refresh_from_db()
        today = timezone.localdate()
        profile.date_of_birth = today.replace(year=today.year - 30, day=1)
        # 10*55 + 6.25*160 - 5*30 - 161 = 1239, times 1.375 = 1703.6
        self.assertEqual(get_targets(profile)["calories"], 1700)
        profile.weight_kg = 30
        profile.primary_goal = "lose-weight"
        self.assertEqual(get_targets(profile)["calories"], 1200)


# Tests for the foods that users add themselves.
class OwnFoodTests(AccountTestCase):

    # Two users, and one food of the admin.
    def setUp(self):
        self.user = self.make_finished_user("u@example.com")
        self.other = self.make_finished_user("o@example.com")
        self.rice = Food.objects.get(name="Steamed white rice")
        self.client.force_login(self.user)

    # Send the "Add your own food" form.
    def send_food(self, **changes):
        data = {"name": "Khichuri", "calories": "300", "protein": "9.5", "fiber": "4", "meal_type": "dinner"}
        return self.client.post(reverse("add_own_food"), {**data, **changes})

    def test_add_and_log_an_own_food(self):
        response = self.send_food(**{f"food_{self.rice.id}": "2"})
        food = Food.objects.get(name="Khichuri")
        self.assertEqual([food.owner, food.serving, food.carbs, food.fiber], [self.user, "1 serving", 0, 4])
        # The new food and the food that was chosen before are both chosen.
        page = self.client.get(response.url)
        self.assertEqual(page.context["selected_foods"], {food.id: 1, self.rice.id: 2})
        self.assertEqual(page.context["selected_type"], "dinner")

        self.client.post(reverse("meals"), {"meal_type": "dinner", f"food_{food.id}": "2"})
        summary = get_day_summary(self.user, timezone.localdate())
        self.assertEqual([summary["totals"]["calories"], summary["totals"]["protein"]], [600, 19])
        self.assertContains(self.client.get(reverse("meals")), "Fiber 8 g")

    def test_own_food_while_editing_a_meal(self):
        meal = Meal.objects.create(user=self.user, meal_type="lunch")
        response = self.send_food(edited_meal=meal.id)
        self.assertIn(reverse("edit_meal", args=[meal.id]), response.url)
        others_meal = Meal.objects.create(user=self.other, meal_type="lunch")
        self.assertEqual(self.send_food(name="Bhorta", edited_meal=others_meal.id).status_code, 404)

    def test_own_food_is_private(self):
        self.send_food()
        food = Food.objects.get(name="Khichuri")
        self.client.force_login(self.other)
        self.assertNotContains(self.client.get(reverse("meals")), "Khichuri")
        self.assertNotContains(self.client.get(reverse("search") + "?q=khich"), "300 kcal")
        self.assertEqual(self.client.post(reverse("change_favorite", args=[food.id])).status_code, 404)
        self.client.post(reverse("meals"), {"meal_type": "lunch", f"food_{food.id}": "1"})
        self.assertEqual(Meal.objects.count(), 0)
        # Another user can add a food with the same name.
        self.send_food()
        self.assertEqual(Food.objects.filter(name="Khichuri").count(), 2)

    def test_wrong_own_foods_are_not_saved(self):
        count = Food.objects.count()
        for changes in [
            {"name": ""}, {"name": "steamed WHITE rice"}, {"calories": ""}, {"calories": "-1"},
            {"protein": "many"}, {"fiber": "-1"}, {"fat": "NaN"},
        ]:
            page = self.send_food(**{f"food_{self.rice.id}": "3", **changes})
            self.assertContains(page, "own-food-error")
            self.assertEqual(page.context["selected_foods"], {self.rice.id: 3})
        self.assertEqual(Food.objects.count(), count)
        self.client.force_login(self.make_user("a@example.com", "admin"))
        self.assertEqual(self.send_food().status_code, 302)
        self.assertEqual(Food.objects.count(), count)


# Tests for the ticks on the meal plans page.
class MealTickTests(AccountTestCase):

    def test_logged_meals_get_a_tick(self):
        user = self.make_finished_user("u@example.com")
        self.client.force_login(user)
        url = reverse("meal_plans")
        self.assertNotContains(self.client.get(url), "is-done")
        meal = Meal.objects.create(user=user, meal_type="lunch")
        Meal.objects.create(user=self.make_finished_user("o@example.com"), meal_type="dinner")
        page = self.client.get(url)
        self.assertContains(page, "is-done", count=1)
        self.assertEqual(page.context["logged_types"], {"lunch"})
        # Tomorrow has no tick, and a deleted meal loses its tick.
        self.assertNotContains(self.client.get(url + "?day=2"), "is-done")
        meal.delete()
        self.assertNotContains(self.client.get(url), "is-done")


# Tests for the "Favorites" tab of the meal logger.
class FavoriteFoodTests(AccountTestCase):

    def setUp(self):
        self.user = self.make_finished_user("u@test.com")
        self.food = Food.objects.first()
        self.address = reverse("change_favorite", args=[self.food.id])
        self.client.force_login(self.user)

    def test_save_and_unsave_a_food(self):
        self.assertEqual(self.client.post(self.address).json(), {"saved": True})
        response = self.client.get(reverse("meals"))
        self.assertEqual(response.context["favorite_food_ids"], {self.food.id})
        self.assertContains(response, '<span id="favorite-count">1</span>', html=True)
        self.assertContains(response, ">Saved</a>", count=1)
        self.assertEqual(self.client.post(self.address).json(), {"saved": False})
        self.assertEqual(FavoriteFood.objects.count(), 0)

    def test_same_food_cannot_be_saved_twice(self):
        FavoriteFood.objects.create(user=self.user, food=self.food)
        with self.assertRaises(IntegrityError), transaction.atomic():
            FavoriteFood.objects.create(user=self.user, food=self.food)

    def test_every_user_has_own_favorites(self):
        self.client.post(self.address)
        self.client.force_login(self.make_finished_user("other@test.com"))
        response = self.client.get(reverse("meals"))
        self.assertEqual(response.context["favorite_food_ids"], set())
        # Saving the same food does not remove it for the first user.
        self.assertEqual(self.client.post(self.address).json(), {"saved": True})
        self.assertEqual(FavoriteFood.objects.count(), 2)

    def test_wrong_requests_change_nothing(self):
        self.assertEqual(self.client.get(self.address).status_code, 405)
        response = self.client.post(reverse("change_favorite", args=[9999]))
        self.assertEqual(response.status_code, 404)
        self.client.force_login(self.make_user("a@test.com", "admin"))
        self.assertRedirects(self.client.post(self.address), reverse("admin_dashboard"))
        self.client.logout()
        self.assertIn(reverse("login"), self.client.post(self.address).url)
        self.assertEqual(FavoriteFood.objects.count(), 0)


# Tests for the search boxes and the search page.
class SearchTests(AccountTestCase):

    # Two users with the same dietitian. Both have the same kind of data.
    def setUp(self):
        self.dietitian = self.make_dietitian("d@test.com", "approved").user
        self.dietitian.first_name = "Dana"
        self.dietitian.save()
        self.user = self.make_client("u@test.com")
        self.other_user = self.make_client("other@test.com")
        self.client.force_login(self.user)

    # Create a finished user of the dietitian.
    def make_client(self, email):
        user = self.make_finished_user(email)
        user.profile.dietitian = self.dietitian
        user.profile.save()
        return user

    # Search and return the results, for example {"Foods": ["Banana"]}.
    def search(self, text):
        response = self.client.get(reverse("search"), {"q": text})
        return {
            heading: [row["title"] for row in rows]
            for heading, rows in response.context["groups"]
        }

    # Log a meal with one food.
    def log_meal(self, user, food_name, eaten_at=None):
        meal = Meal.objects.create(user=user, meal_type="lunch", eaten_at=eaten_at or timezone.now())
        MealItem.objects.create(meal=meal, food=Food.objects.get(name=food_name))
        return meal

    def test_own_meals_are_found_and_the_link_works(self):
        old = self.log_meal(self.user, "Banana", timezone.now() - timedelta(days=90))
        self.log_meal(self.other_user, "Banana")
        self.assertEqual(self.search("BANAN")["Meals"], ["Banana"])
        self.assertEqual(self.search("lunch")["Meals"], ["Banana"])
        response = self.client.get(reverse("search"), {"q": "banana"})
        link = dict(response.context["groups"])["Meals"][0]["link"]
        self.assertEqual(link, reverse("edit_meal", args=[old.id]) + "#meal-logger")
        self.assertEqual(self.client.get(link).status_code, 200)

    def test_foods_and_recipes_are_found_by_everyone(self):
        results = self.search("banana")
        self.assertIn("Banana", results["Foods"])
        self.assertIn("Banana with Greek yogurt", results["Recipes"])
        self.assertNotIn("Meals", results)

    def test_only_own_published_plans_are_found(self):
        today = timezone.localdate()
        for user, status, days in [
            (self.user, "published", 0), (self.user, "draft", 10), (self.other_user, "published", 0),
        ]:
            MealPlan.objects.create(
                client=user, dietitian=self.dietitian, status=status,
                start_date=today + timedelta(days=days), notes="Eat slowly",
            )
        own = MealPlan.objects.get(client=self.user, status="published")
        recipe = Recipe.objects.first()
        for day in [1, 2]:
            MealPlanItem.objects.create(plan=own, day_number=day, meal_type="lunch", recipe=recipe)
        for text in ["slowly", "dana", recipe.title]:
            self.assertEqual(len(self.search(text)["Meal plans"]), 1)

    def test_habits_are_found_by_word_or_date(self):
        day = date(2026, 3, 5)
        for user, amount in [(self.user, 250), (self.other_user, 999)]:
            drunk_at = timezone.make_aware(datetime(2026, 3, 5, 9, 0))
            WaterEntry.objects.create(user=user, amount_ml=amount, drunk_at=drunk_at)
            SleepEntry.objects.create(user=user, date=day, bedtime="23:00", wake_time="06:30")
            WeightEntry.objects.create(user=user, date=day, weight_kg=60)
        self.assertEqual(self.search("Water")["Habits"], ["Water: 250 ml"])
        self.assertEqual(self.search("sleep")["Habits"], ["Sleep: 7h 30m"])
        self.assertEqual(self.search("weight")["Habits"], ["Weight: 60.0 kg"])
        self.assertEqual(len(self.search("2026-03-05")["Habits"]), 3)
        for text in ["2026-03-06", "2026-13-45", "250"]:
            self.assertNotIn("Habits", self.search(text))

    def test_only_the_chat_with_the_current_dietitian_is_searched(self):
        old_dietitian = self.make_dietitian("old@test.com", "approved").user
        Message.objects.create(sender=self.dietitian, receiver=self.user, text="Try lentils A")
        Message.objects.create(sender=self.user, receiver=self.dietitian, text="Lentils are nice B")
        Message.objects.create(sender=old_dietitian, receiver=self.user, text="Old lentils C")
        Message.objects.create(sender=self.dietitian, receiver=self.other_user, text="Secret lentils D")
        self.assertEqual(self.search("lentils")["Messages"], ["Lentils are nice B", "Try lentils A"])
        self.user.profile.dietitian = None
        self.user.profile.save()
        self.assertNotIn("Messages", self.search("lentils"))

    def test_articles_and_settings_are_found(self):
        self.assertEqual(self.search("password"), {"Pages": ["Security"]})
        self.assertIn("Make meal prep work for your week", self.search("meal prep")["Pages"])

    # Every title in the fixed list must really be on its page.
    def test_fixed_list_matches_the_pages(self):
        for title, detail, page, section in PAGES:
            response = self.client.get(reverse(page))
            self.assertContains(response, escape(title))
            self.assertContains(response, f'id="{section[1:]}"')

    def test_at_most_ten_results(self):
        for number in range(12):
            self.log_meal(self.user, "Banana")
            WaterEntry.objects.create(user=self.user, amount_ml=100, drunk_at=timezone.now())
        self.assertEqual(len(self.search("banana")["Meals"]), 10)
        self.assertEqual(len(self.search("water")["Habits"]), 10)

    def test_empty_search_and_no_results(self):
        for text in ["", "   "]:
            response = self.client.get(reverse("search"), {"q": text})
            self.assertContains(response, "Type a word in the search box")
        response = self.client.get(reverse("search"), {"q": "<b>zzz</b>"})
        self.assertContains(response, "No results found")
        # Special signs are shown as text and have no meaning in the search.
        self.assertNotContains(response, "<b>zzz")
        self.assertEqual(self.search("%"), {})

    def test_every_page_opens_the_right_search(self):
        for page in ["overview", "meals", "habits", "meal_plans", "client_messages",
                     "recipes_guides", "user_profile", "search"]:
            response = self.client.get(reverse(page))
            self.assertContains(response, f'<form id="search-form" action="{reverse("search")}"')
        response = self.client.get(reverse("my_dietitian"))
        self.assertContains(response, f'action="{reverse("my_dietitian")}#dietitian-directory" method="get" hidden')

    def test_other_roles_and_visitors_cannot_search(self):
        self.client.force_login(self.dietitian)
        self.assertRedirects(self.client.get(reverse("search")), reverse("dietitian_dashboard"))
        self.client.logout()
        self.assertIn(reverse("login"), self.client.get(reverse("search")).url)
