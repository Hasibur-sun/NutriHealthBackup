from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .account_forms import (
    ContactForm,
    DietitianApplicationForm,
    DietitianRegisterForm,
    LoginForm,
    ProfileStep1Form,
    ProfileStep2Form,
    ProfileStep3Form,
    RegisterForm,
)
from ..models import DietitianProfile, Profile
from ..shared.common import (
    create_account,
    get_start_page,
    is_approved_dietitian,
    is_ready_user,
    save_weight_today,
    show_profile_page,
)

# Accounts: home page, register, login, dietitian application, profile setup and password.


# ---------- Public pages ----------

# Show the public landing page.
def home(request):
    return render(request, "tracker/accounts/home.html")


# Show the Contact page and save a message for the admin.
def contact(request):
    form = ContactForm()
    if request.method == "POST":
        form = ContactForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect(reverse("contact") + "?sent=yes")
    return render(request, "tracker/accounts/contact.html", {
        "form": form,
        "sent": "sent" in request.GET,
    })


# Show the terms of use.
def terms(request):
    return render(request, "tracker/accounts/terms.html")


# Show the privacy policy.
def privacy(request):
    return render(request, "tracker/accounts/privacy.html")


# Show the registration page and create user or dietitian accounts.
# /register/?type=dietitian opens the page with the "Dietitian" tab selected.
def register(request):
    if request.user.is_authenticated:
        return redirect(get_start_page(request.user))

    user_form = RegisterForm()
    dietitian_form = DietitianRegisterForm()
    # Anything that is not "dietitian" becomes a normal user, never an admin.
    account_type = request.POST.get("account-type") or request.GET.get("type")
    is_dietitian = account_type == "dietitian"

    if request.method == "POST" and is_dietitian:
        dietitian_form = DietitianRegisterForm(request.POST)
        if dietitian_form.is_valid():
            data = dietitian_form.cleaned_data
            user = create_account(data, "dietitian")
            DietitianProfile.objects.create(
                user=user, registration_number=data["professional_id"]
            )
            # Remember who is asking. The dietitian is not logged in yet.
            request.session["applicant_id"] = user.id
            return redirect("apply_dietitian")
    elif request.method == "POST":
        user_form = RegisterForm(request.POST)
        if user_form.is_valid():
            user = create_account(user_form.cleaned_data, "user")
            login(request, user)
            return redirect("profile_step_1")

    return render(request, "tracker/accounts/register.html", {
        "user_form": user_form,
        "dietitian_form": dietitian_form,
        "is_dietitian": is_dietitian,
    })


# Return an error message if this account may not log in, or "" if it may.
def get_login_error(user):
    if user is None:
        return "The email or password is not correct."
    if user.role == "dietitian":
        if DietitianProfile.objects.filter(user=user, status="rejected").exists():
            return "Your dietitian application was not approved."
    return ""


# Show the login page, check the password and send each role to its own page.
def login_page(request):
    if request.user.is_authenticated:
        return redirect(get_start_page(request.user))

    form = LoginForm()
    error = ""
    if request.method == "POST":
        form = LoginForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data["email"].lower()
            password = form.cleaned_data["password"]
            user = authenticate(request, username=email, password=password)
            error = get_login_error(user)
            if not error:
                return finish_login(request, user, form.cleaned_data["remember"])

    return render(request, "tracker/accounts/login.html", {
        "form": form,
        "error": error,
        "selected_role": request.POST.get("role", "user"),
    })


# Log the account in. Dietitians who are still waiting are not logged in.
def finish_login(request, user, remember):
    if user.role == "dietitian" and not is_approved_dietitian(user):
        # Remember who is asking, so the status page can show the real status.
        request.session["applicant_id"] = user.id
        return redirect("application_status")
    login(request, user)
    if not remember:
        # 0 means: forget the login when the browser is closed.
        request.session.set_expiry(0)
    return redirect(get_start_page(user))


# Log out and go back to the login page.
@require_POST
def logout_page(request):
    logout(request)
    return redirect("login")


# Return the dietitian profile of the person who is asking, or None.
# applicant_id is saved in the session when a waiting dietitian registers or signs in.
def get_applicant(request):
    applicant_id = request.user.id or request.session.get("applicant_id")
    return DietitianProfile.objects.filter(user_id=applicant_id).first()


# Show and save the application details. Only a waiting dietitian can do this.
def apply_dietitian(request):
    profile = get_applicant(request)
    if profile is None or profile.status != "pending":
        # The status view sends everybody else to the right page.
        return redirect("application_status")

    form = DietitianApplicationForm(instance=profile)
    if request.method == "POST":
        form = DietitianApplicationForm(request.POST, instance=profile)
        if form.is_valid():
            form.save()
            return redirect("application_status")
    return render(request, "tracker/accounts/application_details.html", {"form": form})


# Show a waiting or approved dietitian the status of the application.
# Everybody else goes to the login page.
def application_status(request):
    profile = get_applicant(request)
    if profile and profile.status == "approved":
        return render(request, "tracker/accounts/application_approved.html")
    if profile and profile.status == "pending":
        # The specialty is empty until the details are filled in.
        if not profile.specialty:
            return redirect("apply_dietitian")
        return render(request, "tracker/accounts/application_status.html")
    # Log out a rejected dietitian. Otherwise the login page would send them back here.
    if request.user.is_authenticated and request.user.role == "dietitian":
        logout(request)
    return redirect("login")


# ---------- Profile setup (users only) ----------

# Show and save one profile step. The three step views below use this.
def profile_step(request, step_number, form_class, next_page):
    if request.user.role != "user":
        return redirect(get_start_page(request.user))

    profile, created = Profile.objects.get_or_create(user=request.user)
    form = form_class(instance=profile)
    if request.method == "POST":
        form = form_class(request.POST, instance=profile)
        save_and_exit = "save_and_exit" in request.POST
        if save_and_exit:
            # The user is leaving early, so empty answers are allowed.
            for field in form.fields.values():
                field.required = False
        if form.is_valid():
            form.save()
            # Only step 1 has a weight. It is empty if the user left early.
            if "weight_kg" in form.changed_data and profile.weight_kg:
                save_weight_today(request.user, profile.weight_kg)
            return redirect("home" if save_and_exit else next_page)
    template = f"tracker/accounts/profile_step_{step_number}.html"
    return render(request, template, {"form": form, "step_number": step_number})


# Step 1: date of birth, sex, height and weight.
@login_required
def profile_step_1(request):
    return profile_step(request, 1, ProfileStep1Form, "profile_step_2")


# Step 2: activity, eating preference and meals per day.
@login_required
def profile_step_2(request):
    return profile_step(request, 2, ProfileStep2Form, "profile_step_3")


# Step 3: goal and habits. After this, go to the overview.
@login_required
def profile_step_3(request):
    return profile_step(request, 3, ProfileStep3Form, "overview")


# ---------- Change password (all roles) ----------

# Change the password of the person who is logged in. Django's form checks the old
# password and the password rules. Users do it on their profile page, and
# dietitians and admins have their own small page.
@login_required
def change_password(request):
    has_profile_page = is_ready_user(request.user)
    form = PasswordChangeForm(request.user)
    if request.method == "POST":
        form = PasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            form.save()
            # Without this line, the new password would log the person out.
            update_session_auth_hash(request, form.user)
            messages.success(request, "Your password is changed.")
            return redirect("user_profile" if has_profile_page else "change_password")
        if has_profile_page:
            return show_profile_page(request, "password_form", form)
    elif has_profile_page:
        return redirect(reverse("user_profile") + "#change-password")
    return render(request, "tracker/accounts/change_password.html", {
        "form": form,
        "start_page": reverse(get_start_page(request.user)),
    })
