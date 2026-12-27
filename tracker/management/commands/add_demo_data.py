from datetime import date, datetime, time, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from tracker.models import (
    CalorieLimit,
    DietitianProfile,
    FavoriteFood,
    Food,
    Meal,
    MealItem,
    MealPlan,
    MealPlanItem,
    Message,
    Notification,
    Profile,
    Recipe,
    SleepEntry,
    User,
    WaterEntry,
    WeightEntry,
)

# Adds made-up people for showing and testing the website on your own computer:
#     venv\Scripts\python manage.py add_demo_data
# Never use these accounts on a real website, because everybody can read the password here.

# All demo accounts have this password. The login name is the email.
DEMO_PASSWORD = "Demo-Mango-2026"

# Email, first name, last name, specialty, years of experience, institution, status
DIETITIANS = [
    ("nadia.dietitian@example.com", "Nadia", "Islam", "Clinical nutrition", 8,
     "University of Dhaka", "approved"),
    ("tanvir.dietitian@example.com", "Tanvir", "Ahmed", "Sports nutrition", 5,
     "Bangladesh Agricultural University", "approved"),
    ("farhana.dietitian@example.com", "Farhana", "Karim", "Child nutrition", 3,
     "Khulna University", "pending"),
]

# Email, first name, last name, birthday, sex, height, first weight, weight change per day,
# goal, number of the dietitian in the list above
USERS = [
    ("rahim.user@example.com", "Rahim", "Uddin", date(1998, 4, 12), "male", 172, 82.0, -0.1,
     "lose-weight", 0),
    ("sadia.user@example.com", "Sadia", "Rahman", date(2001, 9, 3), "female", 160, 54.0, 0.0,
     "maintain", 0),
    ("imran.user@example.com", "Imran", "Hossain", date(2003, 1, 25), "male", 178, 60.0, 0.1,
     "gain-weight", 1),
    ("mitu.user@example.com", "Mitu", "Akter", date(1995, 7, 18), "female", 157, 66.0, -0.05,
     "healthier-habits", None),
]

# Meal type, hour, and the foods with their servings
MEALS = [
    ("breakfast", 8, [("Steel Cut Oats", 1), ("Banana", 1)]),
    ("lunch", 13, [("Steamed white rice", 2), ("Chicken curry", 1)]),
    ("snack", 17, [("Greek Yogurt (Non-fat)", 1), ("Hass Avocado", 1)]),
    ("dinner", 20, [("Whole wheat bread", 2), ("Boiled egg", 2), ("Baby Spinach", 1)]),
]

DAYS = 14


# Return the date and time of one hour on one day.
def make_time(day, hour):
    return timezone.make_aware(datetime.combine(day, time(hour)))


# Create one account with a hashed password.
def add_account(email, first_name, last_name, role):
    return User.objects.create_user(
        username=email, email=email, password=DEMO_PASSWORD,
        first_name=first_name, last_name=last_name, role=role,
    )


# Create the dietitians and return them in a list.
def add_dietitians():
    dietitians = []
    for number, row in enumerate(DIETITIANS, start=1):
        email, first_name, last_name, specialty, years, institution, status = row
        user = add_account(email, first_name, last_name, "dietitian")
        DietitianProfile.objects.create(
            user=user, registration_number=f"DEMO-{number}", status=status,
            specialty=specialty, experience_years=years, institution=institution,
        )
        dietitians.append(user)
    return dietitians


# Add the meals and the water of one day. Times that are still to come are left out.
def add_meals_and_water(user, day):
    now = timezone.now()
    for meal_type, hour, foods in MEALS:
        eaten_at = make_time(day, hour)
        if eaten_at > now:
            continue
        meal = Meal.objects.create(user=user, meal_type=meal_type, eaten_at=eaten_at)
        for food_name, servings in foods:
            food = Food.objects.get(name=food_name)
            MealItem.objects.create(meal=meal, food=food, servings=servings)
        WaterEntry.objects.create(user=user, amount_ml=500, drunk_at=eaten_at)


# Add the last 14 days of meals, water, sleep and weight.
def add_history(user, first_weight, change_per_day):
    today = timezone.localdate()
    for number in range(DAYS):
        day = today - timedelta(days=DAYS - 1 - number)
        add_meals_and_water(user, day)
        SleepEntry.objects.create(
            user=user, date=day, bedtime=time(23, number * 3), wake_time=time(6, 45)
        )
        weight = round(first_weight + change_per_day * number, 1)
        WeightEntry.objects.create(user=user, date=day, weight_kg=weight)
    # The profile always has the newest weight.
    Profile.objects.filter(user=user).update(weight_kg=weight)
    FavoriteFood.objects.create(user=user, food=Food.objects.get(name="Banana"))


# Publish a 7-day plan that starts today, with one recipe for each meal.
def add_plan(client, dietitian):
    plan = MealPlan.objects.create(
        client=client, dietitian=dietitian, start_date=timezone.localdate(),
        status="published", notes="Drink water before each meal and eat slowly.",
    )
    for meal_type, label in Meal.MEAL_TYPE_CHOICES:
        recipes = list(Recipe.objects.filter(category=meal_type, dietitian=None).order_by("id"))
        for day_number in range(1, 8):
            # % starts the list of recipes again when it ends.
            recipe = recipes[day_number % len(recipes)]
            MealPlanItem.objects.create(
                plan=plan, day_number=day_number, meal_type=meal_type, recipe=recipe
            )
    Notification.objects.create(
        user=client, text=f"{dietitian.get_full_name()} published your meal plan.",
        link="/meal-plans/",
    )


# Add a short chat. The last message is new for the dietitian.
def add_chat(client, dietitian):
    now = timezone.now()
    Message.objects.create(
        sender=client, receiver=dietitian, is_read=True, created_at=now - timedelta(hours=3),
        text="Hello! Can I eat rice at night?",
    )
    Message.objects.create(
        sender=dietitian, receiver=client, is_read=True, created_at=now - timedelta(hours=2),
        text="Yes, but keep it to one small serving and add vegetables.", category="diet",
    )
    Message.objects.create(
        sender=client, receiver=dietitian, created_at=now - timedelta(hours=1),
        text="Thank you, I will try it today.",
    )


# Create the users with their history. Users with a dietitian also get a plan and a chat.
def add_users(dietitians):
    for row in USERS:
        email, first_name, last_name, birthday, sex, height = row[:6]
        first_weight, change_per_day, goal, dietitian_number = row[6:]
        dietitian = None if dietitian_number is None else dietitians[dietitian_number]
        user = add_account(email, first_name, last_name, "user")
        Profile.objects.create(
            user=user, date_of_birth=birthday, sex=sex, height_cm=height,
            weight_kg=first_weight, activity_level="moderate", eating_style="omnivore",
            meals_per_day="4", primary_goal=goal, focus_water=True, focus_track_meals=True,
            dietitian=dietitian,
        )
        add_history(user, first_weight, change_per_day)
        if dietitian:
            CalorieLimit.objects.create(client=user, date=timezone.localdate(), calories=1800)
            add_plan(user, dietitian)
            add_chat(user, dietitian)


# Django runs handle() when somebody types "manage.py add_demo_data".
class Command(BaseCommand):
    help = "Adds made-up users and dietitians for a demo on your own computer."

    # Either everything is saved or nothing.
    @transaction.atomic
    def handle(self, *args, **options):
        emails = [row[0] for row in DIETITIANS + USERS]
        if User.objects.filter(email__in=emails).exists():
            raise CommandError("The demo accounts exist already, so nothing was added.")
        add_users(add_dietitians())
        self.stdout.write("Added these accounts. The password is in add_demo_data.py:")
        for email in emails:
            self.stdout.write(f"  {email}")
