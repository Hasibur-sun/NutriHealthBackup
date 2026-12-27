import shutil
import tempfile
from datetime import date

from django.test import TestCase, override_settings
from django.urls import reverse

from ..models import DietitianProfile, Profile, User

# Shared setup for all tests. Ask the team before changing it.


PASSWORD = "Green-Salad-42"


# Helper functions that all the test classes below share.
class AccountTestCase(TestCase):

    # Create an account for a test.
    def make_user(self, email, role):
        return User.objects.create_user(
            username=email, email=email, password=PASSWORD, role=role
        )

    # Create a dietitian with the given approval status.
    def make_dietitian(self, email, status):
        user = self.make_user(email, "dietitian")
        return DietitianProfile.objects.create(
            user=user, registration_number="RD-1", status=status
        )

    # Create a user who has finished the profile setup.
    def make_finished_user(self, email):
        user = self.make_user(email, "user")
        Profile.objects.create(
            user=user, date_of_birth=date(2000, 1, 1), sex="female", height_cm=160,
            weight_kg=55, activity_level="light", eating_style="vegan",
            meals_per_day="3", primary_goal="maintain",
        )
        return user

    # Send the login form.
    def send_login(self, email, password=PASSWORD, **extra):
        data = {"email": email, "password": password, "role": "user", **extra}
        return self.client.post(reverse("login"), data)

    # Send the registration form.
    def send_register(self, account_type, **changes):
        data = {
            "account-type": account_type, "full_name": "Test Person",
            "email": "New@Example.com", "password": PASSWORD,
            "confirm_password": PASSWORD, "terms": "on", "professional_id": "RD-9",
        }
        data.update(changes)
        return self.client.post(reverse("register"), data)


# A test class for uploads. The files go to a temporary folder, which is deleted
# after the tests, so the real media folder is not touched.
class UploadTestCase(AccountTestCase):

    # Use a new temporary folder for each test.
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.settings_change = override_settings(MEDIA_ROOT=self.folder)
        self.settings_change.enable()

    # Delete the temporary folder.
    def tearDown(self):
        self.settings_change.disable()
        shutil.rmtree(self.folder, ignore_errors=True)
