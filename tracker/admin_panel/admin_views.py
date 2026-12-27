import csv

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.crypto import get_random_string
from django.views.decorators.http import require_POST

from .admin_forms import AddUserForm, AssignDietitianForm, FoodForm
from ..models import ContactMessage, DietitianProfile, Food, MealItem, Profile, User
from .reports import get_report
from ..shared.common import create_account, get_start_page

# The admin page and its actions.


# ---------- Admin ----------

# The picture of a new food, because the form does not ask for one.
FOOD_IMAGES = {
    "grains": "images/meal-grain-bowl.jpg",
    "proteins": "images/meal-toast-egg.jpg",
    "produce": "images/meal-chickpea-greens.jpg",
    "dairy": "images/meal-oats.jpg",
}


# Return True if this account is an admin. The role comes from the database.
def is_admin(user):
    return user.role == "admin"


# Go back to one part of the admin page.
def back_to_admin(section):
    return redirect(reverse("admin_dashboard") + "#" + section)


# Keep only the accounts whose name or email contains every search word.
def search_people(people, search):
    for word in search.split():
        people = people.filter(
            Q(first_name__icontains=word) | Q(last_name__icontains=word) | Q(email__icontains=word)
        )
    return people


# Return the waiting dietitians who have filled in their application details.
def get_waiting_dietitians():
    return DietitianProfile.objects.filter(status="pending").exclude(specialty="")


# Read the two report filters. Unknown values become "week" and "regular".
def read_report_filters(request):
    period = request.GET.get("period")
    user_type = request.GET.get("type")
    if period not in ["week", "month"]:
        period = "week"
    if user_type not in ["regular", "irregular"]:
        user_type = "regular"
    return period, user_type


# Show the admin page. The forms are given when they contain mistakes.
# edited_food is the food that the admin is editing.
def show_admin_page(request, user_form=None, food_form=None, edited_food=None):
    search = request.GET.get("q", "").strip()
    users = User.objects.filter(role="user").select_related("profile")
    waiting = User.objects.filter(dietitianprofile__in=get_waiting_dietitians())
    # Removed dietitians stay in the list with "Restore", but they cannot be assigned.
    approved_people = User.objects.filter(role="dietitian", dietitianprofile__status="approved")
    approved = DietitianProfile.objects.filter(status="approved", user__is_active=True)
    # The foods that users added themselves are private, so they are not shown here.
    foods = Food.objects.filter(owner=None)
    period, user_type = read_report_filters(request)
    return render(request, "tracker/admin/admin_dashboard.html", {
        "search": search,
        # The numbers at the top always count everything.
        "user_count": users.count(),
        "pending_count": waiting.count(),
        "food_count": foods.count(),
        "approved_count": approved.count(),
        # The lists only show what matches the search.
        "users": search_people(users, search).order_by("id"),
        "waiting": search_people(waiting, search).select_related("dietitianprofile").order_by("id"),
        "approved_people": search_people(approved_people, search).order_by("id"),
        "foods": foods.filter(name__icontains=search).order_by("name"),
        "approved_dietitians": approved.select_related("user").order_by("id"),
        "goals": Profile.GOAL_CHOICES,
        "food_categories": Food.CATEGORY_CHOICES,
        "user_form": user_form or AddUserForm(),
        "food_form": food_form or FoodForm(),
        "edited_food": edited_food,
        "period": period,
        "user_type": user_type,
        "report": get_report(period, user_type),
        "contact_messages": ContactMessage.objects.order_by("-id"),
    })


# The admin page: users, waiting dietitians, foods and reports.
@login_required
def admin_dashboard(request):
    if not is_admin(request.user):
        return redirect(get_start_page(request.user))
    return show_admin_page(request)


# Create a user account with a temporary password (admin only).
@login_required
def add_user(request):
    if not is_admin(request.user):
        return redirect(get_start_page(request.user))
    if request.method != "POST":
        return back_to_admin("users")
    form = AddUserForm(request.POST)
    if not form.is_valid():
        return show_admin_page(request, user_form=form)

    data = form.cleaned_data
    data["password"] = get_random_string(12)
    # An admin can only add normal users here, never another admin.
    user = create_account(data, "user")
    Profile.objects.create(
        user=user, primary_goal=data["goal"], dietitian=data["dietitian"]
    )
    messages.success(
        request,
        f"{user.email} was added. Temporary password: {data['password']} "
        "(it is shown only once, so copy it now).",
        extra_tags="users",
    )
    return back_to_admin("users")


# Make a user inactive, or active again. An inactive user cannot log in,
# but the meals and habits are kept (admin only).
@login_required
@require_POST
def change_user_status(request, user_id):
    if not is_admin(request.user):
        return redirect(get_start_page(request.user))
    user = get_object_or_404(User, id=user_id, role="user")
    user.is_active = request.POST.get("action") == "restore"
    user.save()
    return back_to_admin("users")


# Give a user a dietitian, or remove the dietitian again (admin only).
@login_required
@require_POST
def assign_dietitian(request, user_id):
    if not is_admin(request.user):
        return redirect(get_start_page(request.user))
    user = get_object_or_404(User, id=user_id, role="user")
    # A user who never opened the profile setup has no profile yet.
    profile, created = Profile.objects.get_or_create(user=user)
    form = AssignDietitianForm(request.POST, instance=profile)
    if form.is_valid():
        profile = form.save(commit=False)
        # The admin has decided, so the request of the user is finished.
        profile.requested_dietitian = None
        profile.save()
    return back_to_admin("users")


# Approve or reject one waiting dietitian (admin only).
@login_required
@require_POST
def review_dietitian(request, dietitian_id):
    if not is_admin(request.user):
        return redirect(get_start_page(request.user))
    dietitian = get_object_or_404(get_waiting_dietitians(), id=dietitian_id)
    decision = request.POST.get("decision")
    if decision in ["approved", "rejected"]:
        dietitian.status = decision
        dietitian.save()
        messages.success(
            request, f"{dietitian.user.email} was {decision}.", extra_tags="dietitians"
        )
    return back_to_admin("dietitians")


# Remove an approved dietitian, or restore the dietitian again. A removed dietitian
# cannot log in, and the users of this dietitian become "Unassigned" (admin only).
@login_required
@require_POST
def change_dietitian_status(request, user_id):
    if not is_admin(request.user):
        return redirect(get_start_page(request.user))
    dietitian = get_object_or_404(
        User, id=user_id, role="dietitian", dietitianprofile__status="approved"
    )
    dietitian.is_active = request.POST.get("action") == "restore"
    dietitian.save()
    if dietitian.is_active:
        text = f"{dietitian.email} was restored."
    else:
        count = Profile.objects.filter(dietitian=dietitian).update(dietitian=None)
        Profile.objects.filter(requested_dietitian=dietitian).update(requested_dietitian=None)
        text = f"{dietitian.email} was removed. Users without a dietitian now: {count}."
    messages.success(request, text, extra_tags="approved")
    return back_to_admin("approved-dietitians")


# Add a food to the food database (admin only).
@login_required
def add_food(request):
    if not is_admin(request.user):
        return redirect(get_start_page(request.user))
    if request.method != "POST":
        return back_to_admin("food")
    form = FoodForm(request.POST)
    if not form.is_valid():
        return show_admin_page(request, food_form=form)
    food = form.save(commit=False)
    # A food without a category gets the picture of the grains.
    food.image = FOOD_IMAGES[food.category or "grains"]
    food.save()
    messages.success(request, f"{food.name} was added.", extra_tags="food")
    return back_to_admin("food")


# Open one food in the food form, and save the new values (admin only).
@login_required
def edit_food(request, food_id):
    if not is_admin(request.user):
        return redirect(get_start_page(request.user))
    food = get_object_or_404(Food, id=food_id, owner=None)
    # The form shows "Grains" and not the saved value "grains".
    form = FoodForm(instance=food, initial={"category": food.get_category_display()})
    if request.method == "POST":
        form = FoodForm(request.POST, instance=food)
        if form.is_valid():
            form.save()
            messages.success(request, f"{food.name} was updated.", extra_tags="food")
            return back_to_admin("food")
    return show_admin_page(request, food_form=form, edited_food=food)


# Delete a food. A food that is used in logged meals is kept (admin only).
@login_required
@require_POST
def delete_food(request, food_id):
    if not is_admin(request.user):
        return redirect(get_start_page(request.user))
    food = get_object_or_404(Food, id=food_id, owner=None)
    if MealItem.objects.filter(food=food).exists():
        text = f"{food.name} cannot be deleted, because users have logged it in their meals."
    else:
        food.delete()
        text = f"{food.name} was deleted."
    messages.info(request, text, extra_tags="food")
    return back_to_admin("food")


# Make a text safe for Excel. A name that starts with "=" would run as a formula.
def make_safe(text):
    if text.startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


# Download the chosen report as a CSV file, which opens in Excel (admin only).
@login_required
def download_report(request):
    if not is_admin(request.user):
        return redirect(get_start_page(request.user))
    period, user_type = read_report_filters(request)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="report-{period}-{user_type}.csv"'
    # This invisible sign tells Excel that the file is UTF-8, so all letters look right.
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(["User", "Email", "Assigned Dietitian", "Period", "User Type", "Avg. Calories"])
    for row in get_report(period, user_type):
        user = row["user"]
        # A user who never opened the profile setup has no profile yet.
        profile = Profile.objects.filter(user=user).first()
        dietitian = "Unassigned"
        if profile and profile.dietitian:
            dietitian = profile.dietitian.get_full_name() or profile.dietitian.email
        average = "" if row["average"] is None else row["average"]
        writer.writerow([
            make_safe(user.get_full_name()), make_safe(user.email), make_safe(dietitian),
            period.title(), user_type.title(), average,
        ])
    return response


# Delete a message from the Contact page (admin only).
@login_required
@require_POST
def delete_contact_message(request, message_id):
    if not is_admin(request.user):
        return redirect(get_start_page(request.user))
    get_object_or_404(ContactMessage, id=message_id).delete()
    return back_to_admin("contact-messages")
