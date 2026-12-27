from django import forms
from django.contrib.auth.password_validation import validate_password

from ..models import ContactMessage, DietitianProfile, Profile
from ..shared.common_forms import check_new_email, check_date_of_birth

# Forms of the accounts part: register, login, dietitian application and profile setup.


# Checks the form on the Contact page.
class ContactForm(forms.ModelForm):
    class Meta:
        model = ContactMessage
        fields = ["name", "email", "text"]


# Checks the "Create account" form for normal users.
class RegisterForm(forms.Form):
    full_name = forms.CharField(max_length=150)
    email = forms.EmailField(max_length=150)
    password = forms.CharField(strip=False)
    confirm_password = forms.CharField(strip=False)
    terms = forms.BooleanField(
        error_messages={"required": "Please agree to the Terms and Privacy Policy."}
    )

    # Save emails in small letters and do not allow the same email twice.
    def clean_email(self):
        return check_new_email(self.cleaned_data["email"])

    # Use Django's password rules (length, common passwords and so on).
    def clean_password(self):
        password = self.cleaned_data["password"]
        validate_password(password)
        return password

    # Check that both passwords are the same.
    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        confirm_password = cleaned_data.get("confirm_password")
        if password and confirm_password and password != confirm_password:
            raise forms.ValidationError("The two passwords do not match.")
        return cleaned_data


# Same as RegisterForm, plus the professional registration number.
class DietitianRegisterForm(RegisterForm):
    professional_id = forms.CharField(max_length=50)


# Checks the login form.
class LoginForm(forms.Form):
    email = forms.EmailField()
    password = forms.CharField(strip=False)
    remember = forms.BooleanField(required=False)


# Checks the application details page of a waiting dietitian. The answers can be empty
# in the table, but not in this form.
class DietitianApplicationForm(forms.ModelForm):
    specialty = forms.CharField(max_length=100)
    experience_years = forms.IntegerField(min_value=0, max_value=80)
    institution = forms.CharField(max_length=150)

    class Meta:
        model = DietitianProfile
        fields = ["specialty", "experience_years", "institution"]


# Profile setup step 1: about you.
class ProfileStep1Form(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ["date_of_birth", "sex", "height_cm", "weight_kg"]
        widgets = {
            "date_of_birth": forms.DateInput(
                format="%Y-%m-%d",
                attrs={"type": "date", "id": "date-of-birth", "autocomplete": "bday"},
            ),
        }

    # Use the shared rule in common_forms.py.
    def clean_date_of_birth(self):
        return check_date_of_birth(self.cleaned_data["date_of_birth"])


# Profile setup step 2: your lifestyle.
class ProfileStep2Form(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ["activity_level", "eating_style", "meals_per_day"]


# Profile setup step 3: your balance.
class ProfileStep3Form(forms.ModelForm):
    class Meta:
        model = Profile
        fields = [
            "primary_goal",
            "focus_balanced_meals",
            "focus_water",
            "focus_regular_meals",
            "focus_track_meals",
        ]
