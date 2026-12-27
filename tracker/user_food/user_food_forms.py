from django import forms

from ..models import Food, Meal
from ..shared.nutrition import get_foods_for

# Forms of the meals page.


# Checks the meal type in the meal logger.
class MealForm(forms.ModelForm):
    class Meta:
        model = Meal
        fields = ["meal_type"]


# Checks a food that a user adds. Only the name and the calories are required.
class OwnFoodForm(forms.ModelForm):
    serving = forms.CharField(max_length=50, required=False)
    calories = forms.IntegerField(min_value=0, max_value=5000)
    protein = forms.DecimalField(min_value=0, max_value=999, decimal_places=1, required=False)
    carbs = forms.DecimalField(min_value=0, max_value=999, decimal_places=1, required=False)
    fat = forms.DecimalField(min_value=0, max_value=999, decimal_places=1, required=False)
    fiber = forms.DecimalField(min_value=0, max_value=999, decimal_places=1, required=False)

    class Meta:
        model = Food
        fields = ["name", "serving", "calories", "protein", "carbs", "fat", "fiber"]

    # Do not allow a food that the user can already choose.
    def clean_name(self):
        name = self.cleaned_data["name"]
        if get_foods_for(self.instance.owner).filter(name__iexact=name).exists():
            raise forms.ValidationError("This food is already in the list.")
        return name

    # An empty serving is saved as "1 serving".
    def clean_serving(self):
        return self.cleaned_data["serving"] or "1 serving"

    # Empty numbers are saved as 0. An empty fiber stays empty, which means "unknown".
    def clean(self):
        cleaned_data = super().clean()
        for field in ["protein", "carbs", "fat"]:
            if field in cleaned_data and cleaned_data[field] is None:
                cleaned_data[field] = 0
        return cleaned_data
