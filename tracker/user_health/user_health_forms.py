from django import forms
from django.core.validators import FileExtensionValidator
from django.utils import timezone

from ..models import Profile, SleepEntry, WaterEntry, WeightEntry
from ..shared.common_forms import check_date_of_birth, check_new_email, check_photo

# Forms of the habits page and the profile page.


# Checks a water entry. The quick add buttons do not send a time.
class WaterForm(forms.ModelForm):
    time = forms.TimeField(required=False)

    class Meta:
        model = WaterEntry
        fields = ["amount_ml"]


# Checks the bedtime and wake time.
class SleepForm(forms.ModelForm):
    class Meta:
        model = SleepEntry
        fields = ["bedtime", "wake_time"]

    # The two times cannot be the same.
    def clean(self):
        cleaned_data = super().clean()
        bedtime = cleaned_data.get("bedtime")
        if bedtime and bedtime == cleaned_data.get("wake_time"):
            raise forms.ValidationError("Bedtime and wake time cannot be the same.")
        return cleaned_data


# Checks the sleep goal.
class SleepGoalForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ["sleep_goal_hours"]


# Checks a weight entry.
class WeightForm(forms.ModelForm):
    class Meta:
        model = WeightEntry
        fields = ["weight_kg", "date"]

    # A weight cannot be saved for a future date or a very old date.
    def clean_date(self):
        day = self.cleaned_data["date"]
        if day.year < 2000:
            raise forms.ValidationError("Choose a date from the year 2000 or later.")
        if day > timezone.localdate():
            raise forms.ValidationError("The date cannot be in the future.")
        return day


# Checks "Personal details" on the profile page.
class PersonalDetailsForm(forms.Form):
    full_name = forms.CharField(max_length=150)
    email = forms.EmailField(max_length=150)
    date_of_birth = forms.DateField()

    # Remember who is editing, so the user can keep the same email.
    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    # Do not allow the email of another account.
    def clean_email(self):
        return check_new_email(self.cleaned_data["email"], self.user.id)

    # Use the shared rule in common_forms.py.
    def clean_date_of_birth(self):
        return check_date_of_birth(self.cleaned_data["date_of_birth"])


# Checks the photo on the profile page.
class PhotoForm(forms.Form):
    photo = forms.FileField(
        validators=[FileExtensionValidator(["png", "jpg", "jpeg", "webp"])]
    )

    # Use the shared rule in common_forms.py.
    def clean_photo(self):
        return check_photo(self.cleaned_data["photo"])


# Checks "Health profile" on the profile page.
class HealthProfileForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ["height_cm", "weight_kg", "activity_level", "primary_goal", "dietary_notes"]


# Checks "Preferences & reminders" on the profile page.
class PreferencesForm(forms.ModelForm):
    units = forms.CharField()

    class Meta:
        model = Profile
        fields = ["remind_water", "remind_meals", "remind_appointments"]

    # All pages use metric units, so do not pretend that imperial units work.
    def clean_units(self):
        if self.cleaned_data["units"] != "metric":
            raise forms.ValidationError("Only metric units (kg, cm, ml) are available.")
        return "metric"
