from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_POST

from .chat import count_unread, get_name, get_recent_messages
from .clients import (
    count_clients_with_plan,
    get_client_info,
    get_clients,
    get_meal_rows,
    get_recent_meals,
    get_review_queue,
    get_weight_history,
    search_clients,
)
from .dietitian_forms import CalorieLimitForm, GuideForm, MealPlanForm, RecipeForm
from ..shared.meal_plans import (
    get_builder_days,
    get_empty_days,
    get_newest_plan,
    get_saved_choices,
    read_choices,
    save_plan,
)
from ..models import CalorieLimit, Guide, Meal, MealPlan, Recipe
from ..shared.notifications import add_notification, check_calorie_limit
from ..shared.nutrition import get_calorie_limit, get_percent
from ..shared.common import (
    get_own_client,
    get_start_page,
    is_ready_dietitian,
    is_ready_user,
    read_day,
    remember_errors,
)

# The pages of an approved dietitian. The message pages are in message_views.py.


# ---------- Dashboard and clients ----------

# Dietitian dashboard with the number of clients and who needs attention.
@login_required
def dietitian_dashboard(request):
    if not is_ready_dietitian(request.user):
        return redirect(get_start_page(request.user))
    clients = get_clients(request.user)
    plan_count = count_clients_with_plan(clients)
    return render(request, "tracker/dietitian/dashboard.html", {
        "active_page": "dashboard",
        "unread_count": count_unread(request.user),
        "client_count": len(clients),
        "plan_count": plan_count,
        "without_plan": len(clients) - plan_count,
        "plan_percent": get_percent(plan_count, len(clients)),
        "review_queue": get_review_queue(clients),
        "recent_meals": get_recent_meals(request.user),
        "recent_messages": get_recent_messages(request.user),
        "today": timezone.localdate(),
        "yesterday": timezone.localdate() - timedelta(days=1),
    })


# Show the dietitian's own clients. ?q= searches by name or client ID.
@login_required
def clients(request):
    if not is_ready_dietitian(request.user):
        return redirect(get_start_page(request.user))
    all_clients = get_clients(request.user)
    plan_count = count_clients_with_plan(all_clients)
    search = request.GET.get("q", "")
    return render(request, "tracker/dietitian/clients.html", {
        "active_page": "clients",
        "unread_count": count_unread(request.user),
        "client_count": len(all_clients),
        "plan_count": plan_count,
        "without_plan": len(all_clients) - plan_count,
        "clients": search_clients(all_clients, search),
        "search": search,
    })


# Show one client: health profile, weight history and the meals of one day.
@login_required
def client_details(request, client_id):
    if not is_ready_dietitian(request.user):
        return redirect(get_start_page(request.user))
    profile = get_own_client(request.user, client_id)
    day = read_day(request.GET.get("date"), allow_future=True)
    meal_rows = get_meal_rows(profile.user, day)
    return render(request, "tracker/dietitian/client_details.html", {
        "client": get_client_info(profile),
        "weight": get_weight_history(profile.user),
        "day": day,
        "meal_rows": meal_rows,
        "total_calories": sum(row["calories"] for row in meal_rows),
        "limit": get_calorie_limit(profile.user, day),
        # A link with a date opens the "Meal Logs" tab.
        "show_meals": "date" in request.GET,
    })


# Save the calorie limit of one client for one date. Saving again replaces it.
@login_required
@require_POST
def save_calorie_limit(request, client_id):
    if not is_ready_dietitian(request.user):
        return redirect(get_start_page(request.user))
    profile = get_own_client(request.user, client_id)
    # The inputs are called "limit-date" and "limit-calories", so the prefix is "limit".
    form = CalorieLimitForm(request.POST, prefix="limit")
    if form.is_valid():
        CalorieLimit.objects.update_or_create(
            client=profile.user,
            date=form.cleaned_data["date"],
            defaults={"calories": form.cleaned_data["calories"]},
        )
        # With a lower limit, today's meals can suddenly be too much.
        if is_ready_user(profile.user):
            check_calorie_limit(profile.user)
    else:
        remember_errors(request, form)
    day = read_day(request.POST.get("limit-date"), allow_future=True)
    return redirect(f"{reverse('client_details', args=[client_id])}?date={day}")


# ---------- Meal plans ----------

# Show the clients with the status of their newest meal plan.
@login_required
def dietitian_meal_plans(request):
    if not is_ready_dietitian(request.user):
        return redirect(get_start_page(request.user))
    clients = get_clients(request.user)
    for client in clients:
        client["plan"] = get_newest_plan(client["user"])
    statuses = [client["plan"].status for client in clients if client["plan"]]
    return render(request, "tracker/dietitian/meal_plans.html", {
        "active_page": "meal-plans",
        "unread_count": count_unread(request.user),
        "clients": clients,
        "published_count": statuses.count("published"),
        "draft_count": statuses.count("draft"),
    })


# Return the plan to open in the builder: the plan with the chosen start date,
# or the newest plan. It is None if there is no plan yet.
def get_builder_plan(client, start_text):
    if start_text:
        start_date = read_day(start_text, allow_future=True)
        return MealPlan.objects.filter(client=client, start_date=start_date).first()
    return get_newest_plan(client)


# Return the mistakes in the plan form. An empty list means everything is fine.
def get_plan_errors(client, form, choices, action, opened_plan_id):
    if not form.is_valid():
        return [error for errors in form.errors.values() for error in errors]

    errors = []
    start_date = form.cleaned_data["start_date"]
    existing = MealPlan.objects.filter(client=client, start_date=start_date).first()
    # A saved plan keeps its start date, so the date must still belong to the opened plan.
    if opened_plan_id and (existing is None or str(existing.id) != opened_plan_id):
        errors.append("The start date of a saved plan cannot be changed.")
    # Do not replace another plan that the dietitian did not open.
    elif existing and not opened_plan_id:
        errors.append("This client already has a plan that starts on this date.")
    empty_days = get_empty_days(choices)
    if action == "publish" and empty_days:
        days = ", ".join(str(day) for day in empty_days)
        errors.append(f"Choose at least one recipe for every day. Empty: day {days}.")
    return errors


# Return what the plan form shows when the page opens: the saved plan or an empty form.
def get_saved_answers(plan, start_text):
    if plan is None:
        start_date = read_day(start_text, allow_future=True)
        return {"choices": {}, "start_value": str(start_date), "notes": "", "plan_id": ""}
    return {
        "choices": get_saved_choices(plan),
        "start_value": str(plan.start_date),
        "notes": plan.notes,
        "plan_id": plan.id,
    }


# Return what the dietitian sent, so the form can show it again after a mistake.
def get_sent_answers(post_data):
    return {
        "choices": read_choices(post_data),
        "start_value": post_data.get("start_date", ""),
        "notes": post_data.get("notes", ""),
        "plan_id": post_data.get("plan_id", ""),
    }


# Save the plan as a draft or publish it. The client gets a notification of a published plan.
def save_and_notify(dietitian, client, form, choices, action):
    status = "published" if action == "publish" else "draft"
    plan = save_plan(
        client, dietitian, form.cleaned_data["start_date"], status,
        form.cleaned_data["notes"], choices,
    )
    if status == "published":
        add_notification(
            client,
            f"{get_name(dietitian)} published a meal plan for you.",
            f"{reverse('meal_plans')}?plan={plan.id}",
        )
    return plan


# Create or change the 7-day meal plan of one client.
@login_required
def plan_builder(request, client_id):
    if not is_ready_dietitian(request.user):
        return redirect(get_start_page(request.user))
    profile = get_own_client(request.user, client_id)
    client = profile.user
    start_text = request.GET.get("start")
    plan = get_builder_plan(client, start_text)
    answers = get_saved_answers(plan, start_text)
    errors = []

    if request.method == "POST":
        form = MealPlanForm(request.POST)
        answers = get_sent_answers(request.POST)
        action = request.POST.get("action")
        errors = get_plan_errors(client, form, answers["choices"], action, answers["plan_id"])
        if not errors:
            plan = save_and_notify(request.user, client, form, answers["choices"], action)
            address = reverse("plan_builder", args=[client_id])
            return redirect(f"{address}?start={plan.start_date}&saved=yes")

    return render(request, "tracker/dietitian/plan_builder.html", {
        "client": get_client_info(profile),
        "current_plan": get_newest_plan(client),
        "weight": get_weight_history(client),
        "recent_meals": Meal.objects.filter(user=client).order_by("-eaten_at")[:3],
        "plan": plan,
        "plan_id": answers["plan_id"],
        "days": get_builder_days(answers["choices"]),
        "start_value": answers["start_value"],
        "notes": answers["notes"],
        "errors": errors,
        # After saving, show the preview instead of the form.
        "saved": plan is not None and "saved" in request.GET and not errors,
    })


# ---------- Resources ----------

# Show the page with the guides and recipes. A form is given when it contains mistakes.
def show_resources_page(request, recipe_form=None, guide_form=None):
    recipes = Recipe.objects.select_related("dietitian").order_by("-id")
    guides = Guide.objects.select_related("dietitian").order_by("-id")
    # Two more PDF guides are files in static/.
    guide_count = guides.count() + 2
    return render(request, "tracker/dietitian/resources.html", {
        "active_page": "resources",
        "unread_count": count_unread(request.user),
        "recipes": recipes,
        "guides": guides,
        "guide_count": guide_count,
        "resource_count": recipes.count() + guide_count,
        "form": recipe_form or RecipeForm(),
        "guide_form": guide_form or GuideForm(),
        "categories": Meal.MEAL_TYPE_CHOICES,
        # "recipe" or "guide" after something was saved.
        "saved": request.GET.get("saved", ""),
    })


# Show the guides and recipes, and save a new recipe.
@login_required
def resources(request):
    if not is_ready_dietitian(request.user):
        return redirect(get_start_page(request.user))
    if request.method == "POST":
        form = RecipeForm(request.POST, request.FILES)
        if not form.is_valid():
            return show_resources_page(request, recipe_form=form)
        recipe = form.save(commit=False)
        recipe.dietitian = request.user
        recipe.save()
        return redirect(reverse("resources") + "?saved=recipe")
    return show_resources_page(request)


# Save a new PDF guide.
@login_required
def add_guide(request):
    if not is_ready_dietitian(request.user):
        return redirect(get_start_page(request.user))
    if request.method != "POST":
        return redirect("resources")
    form = GuideForm(request.POST, request.FILES)
    if not form.is_valid():
        return show_resources_page(request, guide_form=form)
    guide = form.save(commit=False)
    guide.dietitian = request.user
    guide.save()
    return redirect(reverse("resources") + "?saved=guide")


# Open the PDF of a guide. Everybody who is logged in can read it.
# "sameorigin" allows our own Resources page to show the PDF inside the page.
@login_required
@xframe_options_sameorigin
def guide_file(request, guide_id):
    guide = get_object_or_404(Guide, id=guide_id)
    return FileResponse(guide.file.open(), content_type="application/pdf", filename="guide.pdf")
