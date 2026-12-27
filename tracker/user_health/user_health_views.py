from datetime import datetime, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .user_health_forms import (
    HealthProfileForm,
    PersonalDetailsForm,
    PhotoForm,
    PreferencesForm,
    SleepForm,
    SleepGoalForm,
    WaterForm,
    WeightForm,
)
from .habits import (
    get_bmi,
    get_sleep_summary,
    get_water_summary,
    get_weight_summary,
)
from ..models import DietitianProfile, Notification, Profile, SleepEntry, WaterEntry, WeightEntry
from ..shared.common import (
    get_start_page,
    is_ready_dietitian,
    is_ready_user,
    read_day,
    remember_errors,
    save_weight_today,
    show_profile_page,
)

# The health pages of a user: habits, notifications, my dietitian and profile.
# The other user pages are in user_food_views.py.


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
        "requested_id": request.user.profile.requested_dietitian_id,
        "specialties": specialties.values_list("specialty", flat=True).distinct(),
        "search": request.GET.get("q", ""),
        "chosen_specialty": request.GET.get("specialty", ""),
        "chosen_sort": request.GET.get("sort", ""),
    })


# Ask for another dietitian. The admin sees the request and assigns the dietitian.
@login_required
@require_POST
def select_dietitian(request, dietitian_id):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    chosen = get_object_or_404(
        DietitianProfile, user_id=dietitian_id, status="approved", user__is_active=True
    )
    profile = request.user.profile
    if chosen.user_id != profile.dietitian_id:
        profile.requested_dietitian = chosen.user
        profile.save()
        name = chosen.user.get_full_name() or chosen.user.email
        messages.success(request, f"You asked for {name}. The admin will confirm it.")
    return redirect(reverse("my_dietitian") + "#dietitian-directory")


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


# Save a new profile photo. The old photo is deleted.
@login_required
@require_POST
def save_photo(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    form = PhotoForm(request.POST, request.FILES)
    if not form.is_valid():
        return show_profile_page(request, "photo_form", form)
    profile = request.user.profile
    if profile.photo:
        profile.photo.delete(save=False)
    profile.photo = form.cleaned_data["photo"]
    profile.save()
    messages.success(request, "Your profile photo is saved.")
    return redirect("user_profile")


# Show a profile photo. Only the user and the assigned dietitian can see it.
@login_required
def profile_photo(request, user_id):
    profile = get_object_or_404(Profile.objects.exclude(photo=""), user_id=user_id)
    is_own_photo = request.user.id == user_id
    is_own_client = is_ready_dietitian(request.user) and profile.dietitian_id == request.user.id
    if not is_own_photo and not is_own_client:
        raise Http404("This photo does not exist.")
    return FileResponse(profile.photo.open())
