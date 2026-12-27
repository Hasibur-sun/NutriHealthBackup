from datetime import date

from django.contrib import messages
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from ..dietitian.chat import get_initials, get_name
from ..user_health.user_health_forms import HealthProfileForm, PersonalDetailsForm, PreferencesForm
from ..models import DietitianProfile, Profile, User, WeightEntry

# Functions that more than one views file uses. Ask the team before changing them.


# ---------- Role checks ----------

# Return True if this account is a dietitian that the admin has approved.
def is_approved_dietitian(user):
    return DietitianProfile.objects.filter(user=user, status="approved").exists()


# Return the first profile step that is not finished, or None if all are done.
def get_unfinished_step(user):
    profile, created = Profile.objects.get_or_create(user=user)
    if not (profile.date_of_birth and profile.sex and profile.height_cm and profile.weight_kg):
        return "profile_step_1"
    if not (profile.activity_level and profile.eating_style and profile.meals_per_day):
        return "profile_step_2"
    if not profile.primary_goal:
        return "profile_step_3"
    return None


# Return the name of the page this account should see after login.
# The role comes from the database, not from the login page.
def get_start_page(user):
    if user.role == "admin":
        return "admin_dashboard"
    if user.role == "dietitian":
        if is_approved_dietitian(user):
            return "dietitian_dashboard"
        return "application_status"
    return get_unfinished_step(user) or "overview"


# Return True for a normal user who has finished the profile setup.
def is_ready_user(user):
    return get_start_page(user) == "overview"


# Return True for a dietitian who is approved by the admin.
def is_ready_dietitian(user):
    return get_start_page(user) == "dietitian_dashboard"


# ---------- Shared by several pages ----------

# Create the account from a valid registration form.
def create_account(data, role):
    first_name, _, last_name = data["full_name"].partition(" ")
    # create_user() hashes the password. The email is also the username.
    return User.objects.create_user(
        username=data["email"],
        email=data["email"],
        password=data["password"],
        first_name=first_name,
        last_name=last_name,
        role=role,
    )


# Save a weight as today's entry in the weight history of the habits page.
def save_weight_today(user, weight_kg):
    WeightEntry.objects.update_or_create(
        user=user, date=timezone.localdate(), defaults={"weight_kg": weight_kg}
    )


# Turn text like "2026-12-25" into a date. Wrong dates become today.
# Future dates also become today, unless allow_future is True.
def read_day(text, allow_future=False):
    today = timezone.localdate()
    try:
        day = date.fromisoformat(text or "")
    except ValueError:
        return today
    if day.year < 2000 or (day > today and not allow_future):
        return today
    return day


# Remember the errors of a form, so the habits page can show them.
def remember_errors(request, form):
    for errors in form.errors.values():
        for error in errors:
            messages.error(request, error)


# Return the profile of a client. A client of another dietitian gives "404 not found".
def get_own_client(dietitian, client_id):
    return get_object_or_404(
        Profile, user_id=client_id, user__role="user", user__is_active=True, dietitian=dietitian
    )


# Show the profile page. If a form has mistakes, it is given with its name,
# so the page shows the mistakes and what the user typed.
def show_profile_page(request, form_name="", wrong_form=None):
    user = request.user
    forms = {
        "personal_form": PersonalDetailsForm(user, initial={
            "full_name": user.get_full_name(),
            "email": user.email,
            "date_of_birth": str(user.profile.date_of_birth),
        }),
        "health_form": HealthProfileForm(instance=user.profile),
        "preferences_form": PreferencesForm(instance=user.profile, initial={"units": "metric"}),
    }
    if wrong_form:
        forms[form_name] = wrong_form
    return render(request, "tracker/user/user_profile.html", {
        "active_page": "profile",
        "search_text": "Search profile settings",
        "name": get_name(user),
        "initials": get_initials(user),
        "activity_choices": Profile.ACTIVITY_CHOICES,
        "goal_choices": Profile.GOAL_CHOICES,
        "wrong_form": wrong_form,
        **forms,
    })
