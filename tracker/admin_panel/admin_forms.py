from django import forms

from ..models import Food, Profile, User
from ..shared.common_forms import check_new_email

# Forms of the admin page.


# Checks which dietitian the admin assigns to a user. Empty means "Unassigned".
class AssignDietitianForm(forms.ModelForm):
    # Only approved dietitians who are not removed can be chosen.
    dietitian = forms.ModelChoiceField(
        queryset=User.objects.filter(
            role="dietitian", is_active=True, dietitianprofile__status="approved"
        ),
        required=False,
    )

    class Meta:
        model = Profile
        fields = ["dietitian"]


# Checks the "Add User" form of the admin. The goal and the dietitian can be empty.
class AddUserForm(forms.Form):
    full_name = forms.CharField(max_length=150)
    email = forms.EmailField(max_length=150)
    goal = forms.ChoiceField(choices=[("", "")] + Profile.GOAL_CHOICES, required=False)
    dietitian = forms.ModelChoiceField(
        queryset=User.objects.filter(
            role="dietitian", is_active=True, dietitianprofile__status="approved"
        ),
        required=False,
    )

    # Do not allow the same email twice.
    def clean_email(self):
        return check_new_email(self.cleaned_data["email"])


# Checks a new or edited food of the admin. The numbers are for one serving.
# Only the name is required. The other inputs can be empty.
class FoodForm(forms.ModelForm):
    # The admin types the category, so it is normal text here.
    category = forms.CharField(required=False)
    serving = forms.CharField(max_length=50, required=False)
    calories = forms.IntegerField(min_value=0, max_value=5000, required=False)
    protein = forms.DecimalField(min_value=0, max_value=999, decimal_places=1, required=False)
    carbs = forms.DecimalField(min_value=0, max_value=999, decimal_places=1, required=False)
    fat = forms.DecimalField(min_value=0, max_value=999, decimal_places=1, required=False)

    class Meta:
        model = Food
        fields = ["name", "category", "serving", "calories", "protein", "carbs", "fat"]

    # "banana" and "Banana" are the same food. An edited food may keep its own name.
    def clean_name(self):
        name = self.cleaned_data["name"]
        if Food.objects.filter(owner=None, name__iexact=name).exclude(id=self.instance.id).exists():
            raise forms.ValidationError("This food is already in the list.")
        return name

    # Turn the typed category, such as "Grains", into its value "grains".
    def clean_category(self):
        text = self.cleaned_data["category"].lower()
        if not text:
            return ""
        for value, label in Food.CATEGORY_CHOICES:
            if text == label.lower():
                return value
        labels = ", ".join(label for value, label in Food.CATEGORY_CHOICES)
        raise forms.ValidationError(f"Choose one of these: {labels}.")

    # An empty serving is saved as "1 serving".
    def clean_serving(self):
        return self.cleaned_data["serving"] or "1 serving"

    # Empty numbers are saved as 0, because the calorie totals need a number.
    def clean(self):
        cleaned_data = super().clean()
        for field in ["calories", "protein", "carbs", "fat"]:
            if field in cleaned_data and cleaned_data[field] is None:
                cleaned_data[field] = 0
        return cleaned_data
