from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .user_food_forms import MealForm, OwnFoodForm
from ..user_health.habits import (
    get_habits_done,
    get_sleep_summary,
    get_water_summary,
    get_weight_summary,
)
from ..shared.meal_plans import (
    filter_recipes,
    get_average_calories,
    get_current_plan,
    get_day_menu,
    get_day_number,
    get_other_plans,
    get_plan_dates,
)
from ..models import FavoriteFood, Food, Guide, Meal, MealItem, MealPlan, Recipe
from ..shared.notifications import check_calorie_limit
from ..shared.nutrition import (
    get_daily_calories,
    get_day_summary,
    get_foods_for,
    get_logged_types,
    get_meal_groups,
)
from .search import search_everything
from ..shared.common import get_start_page, is_ready_user, remember_errors

# The food pages of a user: overview, meals, meal plans, recipes and search.
# The other user pages are in user_health_views.py.


# ---------- Dashboard ----------

# User dashboard. Other roles are sent to their own page.
@login_required
def overview(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    today = timezone.localdate()
    water = get_water_summary(request.user, today)
    sleep = get_sleep_summary(request.user, today)
    weight = get_weight_summary(request.user, today)
    return render(request, "tracker/user/overview.html", {
        "active_page": "overview",
        "search_text": "Search your overview",
        "summary": get_day_summary(request.user, today),
        "meal_groups": get_meal_groups(request.user, today),
        "daily_calories": get_daily_calories(request.user),
        "water": water,
        "sleep": sleep,
        "habits_done": get_habits_done(water, sleep, weight, today),
    })


# ---------- Meals (users only) ----------

# Show the meals page. If a meal is given, the meal logger opens it for editing.
# own_food_form is given when the form for an own food contains mistakes.
def show_meals_page(request, meal=None, own_food_form=None):
    today = timezone.localdate()
    # After adding an own food, the address or the form contains the chosen foods.
    data = request.POST or request.GET
    selected_foods = {food.id: servings for food, servings in get_chosen_foods(data, request.user)}
    selected_type = data.get("meal_type", "lunch")
    if meal and not selected_foods:
        selected_type = meal.meal_type
        for item in meal.mealitem_set.all():
            selected_foods[item.food_id] = item.servings

    recent_items = MealItem.objects.filter(meal__user=request.user)
    favorites = FavoriteFood.objects.filter(user=request.user)
    return render(request, "tracker/user/meals.html", {
        "active_page": "meals",
        "search_text": "Search meals or foods",
        "summary": get_day_summary(request.user, today),
        "meal_groups": get_meal_groups(request.user, today),
        # "-owner" puts the user's own foods at the top of the list.
        "foods": get_foods_for(request.user).order_by("-owner", "id"),
        "recent_food_ids": set(recent_items.values_list("food_id", flat=True)),
        "favorite_food_ids": set(favorites.values_list("food_id", flat=True)),
        "food_categories": Food.CATEGORY_CHOICES,
        "meal_types": Meal.MEAL_TYPE_CHOICES,
        "selected_type": selected_type,
        "selected_foods": selected_foods,
        "edited_meal": meal,
        "own_food_form": own_food_form or OwnFoodForm(),
    })


# Read the chosen foods from the form. The inputs are named food_1, food_2...
def get_chosen_foods(data, user):
    chosen_foods = []
    for food in get_foods_for(user):
        servings = data.get(f"food_{food.id}", "")
        if servings.isdecimal() and 1 <= int(servings) <= 99:
            chosen_foods.append((food, int(servings)))
    return chosen_foods


# Save a new or edited meal together with its foods.
def save_meal(request, meal):
    form = MealForm(request.POST, instance=meal)
    chosen_foods = get_chosen_foods(request.POST, request.user)
    if not form.is_valid() or not chosen_foods:
        remember_errors(request, form)
        if not chosen_foods:
            messages.error(request, "Choose at least one food for your meal.")
        return redirect("meals")

    # atomic() saves everything or nothing, so a meal never loses its foods.
    with transaction.atomic():
        meal = form.save()
        meal.mealitem_set.all().delete()
        for food, servings in chosen_foods:
            MealItem.objects.create(meal=meal, food=food, servings=servings)
    check_calorie_limit(request.user)
    return redirect(reverse("meals") + "#logged-meals")


# Show today's meals, and add a new meal when the form is sent.
@login_required
def meals(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    if request.method == "POST":
        return save_meal(request, Meal(user=request.user))
    return show_meals_page(request)


# Edit one of the user's own meals.
@login_required
def edit_meal(request, meal_id):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    meal = get_object_or_404(Meal, id=meal_id, user=request.user)
    if request.method == "POST":
        return save_meal(request, meal)
    return show_meals_page(request, meal)


# Delete one of the user's own meals.
@login_required
@require_POST
def delete_meal(request, meal_id):
    meal = get_object_or_404(Meal, id=meal_id, user=request.user)
    meal.delete()
    return redirect(reverse("meals") + "#logged-meals")


# Save a food that the user typed, and choose it in the meal logger. The foods that
# were chosen before go into the address, so they are not lost.
@login_required
def add_own_food(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    if request.method != "POST":
        return redirect("meals")
    # The number of the meal is sent when the user is editing a meal.
    meal = None
    meal_id = request.POST.get("edited_meal", "")
    if meal_id.isdecimal():
        meal = get_object_or_404(Meal, id=meal_id, user=request.user)
    form = OwnFoodForm(request.POST, instance=Food(owner=request.user))
    if not form.is_valid():
        return show_meals_page(request, meal, form)

    food = form.save()
    choices = {"meal_type": request.POST.get("meal_type", "lunch"), f"food_{food.id}": 1}
    for chosen_food, servings in get_chosen_foods(request.POST, request.user):
        choices[f"food_{chosen_food.id}"] = servings
    address = reverse("edit_meal", args=[meal.id]) if meal else reverse("meals")
    return redirect(f"{address}?{urlencode(choices)}#meal-logger")


# Save a food as a favorite, or remove it if it is saved already. meals.js calls
# this with fetch(), so the foods chosen in the meal logger are not lost.
@login_required
@require_POST
def change_favorite(request, food_id):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    food = get_object_or_404(get_foods_for(request.user), id=food_id)
    favorite, created = FavoriteFood.objects.get_or_create(user=request.user, food=food)
    if not created:
        favorite.delete()
    return JsonResponse({"saved": created})


# ---------- Meal plans and recipes (users only) ----------

# Show the user's meal plan. ?day=3 shows day 3, and ?plan=5 shows another plan.
@login_required
def meal_plans(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    plan = get_current_plan(request.user)
    plan_id = request.GET.get("plan", "")
    if plan_id.isdecimal():
        # Drafts and the plans of other users give "404 not found".
        plan = get_object_or_404(
            MealPlan, id=plan_id, client=request.user, status="published"
        )
    day_number = get_day_number(plan, request.GET.get("day"))
    dates = get_plan_dates(plan)
    recipe_filter = request.GET.get("recipes", "all")
    return render(request, "tracker/user/meal_plans.html", {
        "active_page": "meal_plans",
        "search_text": "Search plans and recipes",
        "plan": plan,
        "average_calories": get_average_calories(plan),
        "dates": dates,
        "day": dates[day_number - 1],
        "today": timezone.localdate(),
        "menu": get_day_menu(plan, day_number),
        # These meals get a tick.
        "logged_types": get_logged_types(request.user, dates[day_number - 1]["date"]),
        "other_plans": get_other_plans(request.user, plan),
        "recipes": filter_recipes(recipe_filter),
        "recipe_filter": recipe_filter,
    })


# Show all recipes and the articles.
@login_required
def recipes_guides(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    recipes = Recipe.objects.select_related("dietitian").order_by("-id")
    return render(request, "tracker/user/recipes_guides.html", {
        "active_page": "recipes_guides",
        "search_text": "Search recipes and guides",
        "recipes": recipes,
        "featured": recipes.first(),
        "guides": Guide.objects.select_related("dietitian").order_by("-id"),
    })


# ---------- Search (users only) ----------

# Show everything that matches ?q=word. The queries are in search.py.
@login_required
def search(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    text = request.GET.get("q", "").strip()
    return render(request, "tracker/user/search.html", {
        "search_text": "Search NutriHealth",
        "text": text,
        "groups": search_everything(request.user, text) if text else [],
    })
