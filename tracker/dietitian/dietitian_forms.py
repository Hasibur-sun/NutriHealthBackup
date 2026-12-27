from django import forms
from django.core.validators import FileExtensionValidator

from ..models import CalorieLimit, Guide, MealPlan, Recipe
from ..shared.common_forms import check_photo, check_size, is_pdf

# Forms of the dietitian pages.


# Checks the date and the calories of a daily limit.
class CalorieLimitForm(forms.ModelForm):
    class Meta:
        model = CalorieLimit
        fields = ["date", "calories"]

    # Future dates are fine, because a dietitian can plan ahead.
    def clean_date(self):
        day = self.cleaned_data["date"]
        if day.year < 2000:
            raise forms.ValidationError("Choose a date from the year 2000 or later.")
        return day


# Checks the recipe form on the dietitian's Resources page.
class RecipeForm(forms.ModelForm):
    photo = forms.FileField(
        validators=[FileExtensionValidator(["png", "jpg", "jpeg", "webp"])]
    )

    class Meta:
        model = Recipe
        fields = [
            "title", "category", "ingredients", "instructions",
            "serving", "calories", "allergens", "photo",
        ]

    # The plan page puts this text inside CSS quotes, so remove quotes and backslashes.
    def clean_serving(self):
        serving = self.cleaned_data["serving"].replace('"', "").replace("\\", "")
        serving = " ".join(serving.split())
        if not serving:
            raise forms.ValidationError("Enter a serving size.")
        return serving

    # Use the shared rule in common_forms.py.
    def clean_photo(self):
        return check_photo(self.cleaned_data["photo"])


# Checks the PDF guide form on the dietitian's Resources page.
class GuideForm(forms.ModelForm):
    file = forms.FileField(validators=[FileExtensionValidator(["pdf"])])

    class Meta:
        model = Guide
        fields = ["title", "description", "file"]

    # The file must be a real PDF and not too big.
    def clean_file(self):
        file = self.cleaned_data["file"]
        check_size(file, 10)
        if not is_pdf(file):
            raise forms.ValidationError("The file must be a PDF document.")
        return file


# Checks the start date and the notes of a meal plan.
class MealPlanForm(forms.ModelForm):
    class Meta:
        model = MealPlan
        fields = ["start_date", "notes"]

    # Old plans are not useful, so only accept normal dates.
    def clean_start_date(self):
        start_date = self.cleaned_data["start_date"]
        if not 2000 <= start_date.year <= 2100:
            raise forms.ValidationError("Choose a start date between 2000 and 2100.")
        return start_date
