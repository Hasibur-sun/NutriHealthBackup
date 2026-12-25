from datetime import datetime, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from ..forms import (
    HealthProfileForm,
    MealForm,
    PersonalDetailsForm,
    PreferencesForm,
    SleepForm,
    SleepGoalForm,
    WaterForm,
    WeightForm,
)
from ..helpers.habits import (
    get_bmi,
    get_habits_done,
    get_sleep_summary,
    get_water_summary,
    get_weight_summary,
)
from ..helpers.meal_plans import (
    filter_recipes,
    get_average_calories,
    get_current_plan,
    get_day_menu,
    get_day_number,
    get_other_plans,
    get_plan_dates,
)
from ..models import (
    DietitianProfile,
    FavoriteFood,
    Food,
    Meal,
    MealItem,
    MealPlan,
    Notification,
    Recipe,
    SleepEntry,
    WaterEntry,
    WeightEntry,
)
from ..helpers.notifications import check_calorie_limit
from ..helpers.nutrition import get_daily_calories, get_day_summary, get_meal_groups
from ..helpers.search import search_everything
from .common import (
    get_start_page,
    is_ready_user,
    read_day,
    remember_errors,
    save_weight_today,
    show_profile_page,
)

# The pages of a normal user. The message pages are in message_views.py.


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
def show_meals_page(request, meal=None):
    today = timezone.localdate()
    selected_foods = {}
    selected_type = request.GET.get("meal_type", "lunch")
    if meal:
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
        "foods": Food.objects.order_by("id"),
        "recent_food_ids": set(recent_items.values_list("food_id", flat=True)),
        "favorite_food_ids": set(favorites.values_list("food_id", flat=True)),
        "food_categories": Food.CATEGORY_CHOICES,
        "meal_types": Meal.MEAL_TYPE_CHOICES,
        "selected_type": selected_type,
        "selected_foods": selected_foods,
        "edited_meal": meal,
    })


# Read the chosen foods from the form. The inputs are named food_1, food_2...
def get_chosen_foods(post_data):
    chosen_foods = []
    for food in Food.objects.all():
        servings = post_data.get(f"food_{food.id}", "")
        if servings.isdecimal() and 1 <= int(servings) <= 99:
            chosen_foods.append((food, int(servings)))
    return chosen_foods


# Save a new or edited meal together with its foods.
def save_meal(request, meal):
    form = MealForm(request.POST, instance=meal)
    chosen_foods = get_chosen_foods(request.POST)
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


# Save a food as a favorite, or remove it if it is saved already. meals.js calls
# this with fetch(), so the foods chosen in the meal logger are not lost.
@login_required
@require_POST
def change_favorite(request, food_id):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    food = get_object_or_404(Food, id=food_id)
    favorite, created = FavoriteFood.objects.get_or_create(user=request.user, food=food)
    if not created:
        favorite.delete()
    return JsonResponse({"saved": created})


# ---------- Daily habits (users only) ----------

# Go back to one part of the habits page, on the same day as before.
def back_to_habits(day, section):
    return redirect(f"{reverse('habits')}?date={day}#{section}")


# Show water, sleep and weight for one day. Without ?date= it is today.
@login_required
def habits(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    today = timezone.localdate()
    day = read_day(request.GET.get("date"))
    return render(request, "tracker/user/habits.html", {
        "active_page": "habits",
        "search_text": "Search your habits",
        "day": day,
        "is_today": day == today,
        "today": today,
        "previous_day": day - timedelta(days=1),
        "next_day": day + timedelta(days=1),
        "water": get_water_summary(request.user, day),
        "sleep": get_sleep_summary(request.user, day),
        "weight": get_weight_summary(request.user, day),
        "bmi": get_bmi(request.user.profile),
    })


# Save one drink of water on the chosen day.
@login_required
@require_POST
def add_water(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    day = read_day(request.POST.get("day"))
    form = WaterForm(request.POST)
    if form.is_valid():
        entry = form.save(commit=False)
        entry.user = request.user
        # Without a time (quick add), use the time right now.
        time = form.cleaned_data["time"] or timezone.localtime().time()
        entry.drunk_at = timezone.make_aware(datetime.combine(day, time))
        if entry.drunk_at > timezone.now():
            messages.error(request, "The time cannot be in the future.")
        else:
            entry.save()
    else:
        remember_errors(request, form)
    return back_to_habits(day, "hydration")


# Delete one of the user's own drinks.
@login_required
@require_POST
def delete_water(request, entry_id):
    entry = get_object_or_404(WaterEntry, id=entry_id, user=request.user)
    day = timezone.localdate(entry.drunk_at)
    entry.delete()
    return back_to_habits(day, "hydration")


# Save the sleep of the chosen day. Saving again replaces the old times.
@login_required
@require_POST
def save_sleep(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    day = read_day(request.POST.get("day"))
    form = SleepForm(request.POST)
    if form.is_valid():
        SleepEntry.objects.update_or_create(
            user=request.user, date=day, defaults=form.cleaned_data
        )
    else:
        remember_errors(request, form)
    return back_to_habits(day, "sleep")


# Save how many hours the user wants to sleep.
@login_required
@require_POST
def save_sleep_goal(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    form = SleepGoalForm(request.POST, instance=request.user.profile)
    if form.is_valid():
        form.save()
    else:
        remember_errors(request, form)
    return back_to_habits(read_day(request.POST.get("day")), "sleep")


# Save the weight for the date in the form. Saving again replaces the old weight.
@login_required
@require_POST
def save_weight(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    form = WeightForm(request.POST)
    if not form.is_valid():
        remember_errors(request, form)
        return back_to_habits(read_day(request.POST.get("day")), "weight")

    day = form.cleaned_data["date"]
    WeightEntry.objects.update_or_create(
        user=request.user, date=day, defaults={"weight_kg": form.cleaned_data["weight_kg"]}
    )
    # The profile keeps the newest weight, because the calorie target uses it.
    newest = WeightEntry.objects.filter(user=request.user).order_by("-date").first()
    profile = request.user.profile
    profile.weight_kg = newest.weight_kg
    profile.save()
    return back_to_habits(day, "weight")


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


# ---------- Notifications (users only) ----------

# Mark the user's own notifications as read. notifications.js calls this when the
# popover opens. last_id is the newest one on the page, so newer ones stay unread.
@login_required
@require_POST
def mark_notifications_read(request):
    last_id = request.POST.get("last_id", "")
    if last_id.isdecimal():
        Notification.objects.filter(user=request.user, id__lte=int(last_id)).update(is_read=True)
    # 204 means: done, there is nothing to show.
    return HttpResponse(status=204)


# ---------- My dietitian (users only) ----------

# Return the other approved dietitians. The search, specialty and sort come from the URL.
def find_dietitians(request, assigned):
    profiles = DietitianProfile.objects.filter(status="approved", user__is_active=True)
    if assigned:
        profiles = profiles.exclude(user=assigned)
    for word in request.GET.get("q", "").split():
        profiles = profiles.filter(
            Q(user__first_name__icontains=word)
            | Q(user__last_name__icontains=word)
            | Q(specialty__icontains=word)
        )
    specialty = request.GET.get("specialty", "")
    if specialty:
        profiles = profiles.filter(specialty=specialty)
    order = "-experience_years" if request.GET.get("sort") == "experience" else "id"
    return profiles.select_related("user").order_by(order)


# Show the assigned dietitian and the directory of the other dietitians.
@login_required
def my_dietitian(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    assigned = request.user.profile.dietitian
    approved = DietitianProfile.objects.filter(status="approved", user__is_active=True)
    specialties = approved.exclude(specialty="").order_by("specialty")
    return render(request, "tracker/user/my_dietitian.html", {
        "active_page": "dietitian",
        "search_text": "Search dietitians",
        # None if the admin has not assigned a dietitian yet.
        "assigned": DietitianProfile.objects.filter(user=assigned).first() if assigned else None,
        "dietitians": find_dietitians(request, assigned),
        "specialties": specialties.values_list("specialty", flat=True).distinct(),
        "search": request.GET.get("q", ""),
        "chosen_specialty": request.GET.get("specialty", ""),
        "chosen_sort": request.GET.get("sort", ""),
    })


# ---------- User profile (users only) ----------

# Show the user's own profile.
@login_required
def user_profile(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    return show_profile_page(request)


# Save the name, email and date of birth.
@login_required
@require_POST
def save_personal_details(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    form = PersonalDetailsForm(request.user, request.POST)
    if not form.is_valid():
        return show_profile_page(request, "personal_form", form)

    user = request.user
    user.first_name, _, user.last_name = form.cleaned_data["full_name"].partition(" ")
    # The email is also the username, so both must change together.
    user.email = form.cleaned_data["email"]
    user.username = form.cleaned_data["email"]
    user.save()
    user.profile.date_of_birth = form.cleaned_data["date_of_birth"]
    user.profile.save()
    messages.success(request, "Your personal details are saved.")
    return redirect("user_profile")


# Save the height, weight, activity, goal and notes.
@login_required
@require_POST
def save_health_profile(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    form = HealthProfileForm(request.POST, instance=request.user.profile)
    if not form.is_valid():
        return show_profile_page(request, "health_form", form)

    profile = form.save()
    # A new weight also belongs in the weight history of the habits page.
    if "weight_kg" in form.changed_data:
        save_weight_today(request.user, profile.weight_kg)
    messages.success(request, "Your health profile is saved.")
    return redirect("user_profile")


# Save which reminders the user wants.
@login_required
@require_POST
def save_preferences(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    form = PreferencesForm(request.POST, instance=request.user.profile)
    if not form.is_valid():
        return show_profile_page(request, "preferences_form", form)
    form.save()
    messages.success(request, "Your preferences are saved. Reminders are not sent yet.")
    return redirect("user_profile")
