from django.core import mail
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

from ..models import ContactMessage, DietitianProfile, Profile, User, WeightEntry
from ..shared.base import PASSWORD, AccountTestCase

# Tests for register, login, profile setup, dietitian approval and passwords.


# Tests for creating accounts.
class RegistrationTests(AccountTestCase):

    def test_user_registers_and_starts_profile_setup(self):
        self.assertRedirects(self.send_register("user"), reverse("profile_step_1"))
        user = User.objects.get(email="new@example.com")
        self.assertEqual(user.role, "user")
        self.assertEqual(user.get_full_name(), "Test Person")
        self.assertTrue(user.check_password(PASSWORD))
        self.assertNotEqual(user.password, PASSWORD)

    def test_nobody_can_register_as_admin(self):
        self.send_register("admin", role="admin", is_superuser="on")
        user = User.objects.get(email="new@example.com")
        self.assertEqual(user.role, "user")
        self.assertFalse(user.is_superuser)

    def test_bad_registrations_are_rejected(self):
        self.make_user("used@example.com", "user")
        bad_changes = [
            {"email": "USED@example.com"},
            {"password": "12345678", "confirm_password": "12345678"},
            {"confirm_password": "different"},
            {"terms": ""},
        ]
        for changes in bad_changes:
            for account_type in ["user", "dietitian"]:
                response = self.send_register(account_type, **changes)
                self.assertContains(response, "application-message")
        self.assertEqual(User.objects.count(), 1)

    def test_dietitian_must_wait_for_approval(self):
        self.send_register("dietitian")
        DietitianProfile.objects.update(specialty="Sports")
        self.assertRedirects(self.send_login("new@example.com"), reverse("application_status"))
        self.assertNotIn("_auth_user_id", self.client.session)

        DietitianProfile.objects.update(status="approved")
        self.assertRedirects(self.send_login("new@example.com"), reverse("dietitian_dashboard"))


# Tests for login, logout and page access.
class LoginTests(AccountTestCase):

    def test_rejected_dietitian_cannot_log_in(self):
        self.make_dietitian("no@example.com", "rejected")
        self.assertContains(self.send_login("no@example.com"), "was not approved")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_dietitian_loses_access_when_no_longer_approved(self):
        self.make_dietitian("d@example.com", "approved")
        self.send_login("d@example.com")
        DietitianProfile.objects.update(status="rejected")
        response = self.client.get(reverse("dietitian_dashboard"), follow=True)
        self.assertEqual(response.redirect_chain[-1][0], reverse("login"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_role_comes_from_database_not_login_selector(self):
        self.make_finished_user("u@example.com")
        self.assertRedirects(self.send_login("u@example.com", role="admin"), reverse("overview"))

    def test_admin_goes_to_admin_dashboard(self):
        self.make_user("a@example.com", "admin")
        self.assertRedirects(self.send_login("a@example.com"), reverse("admin_dashboard"))

    def test_wrong_password_shows_error(self):
        self.make_user("u@example.com", "user")
        self.assertContains(self.send_login("u@example.com", "wrong"), "not correct")

    def test_remember_me(self):
        self.make_finished_user("u@example.com")
        self.send_login("u@example.com")
        self.assertTrue(self.client.session.get_expire_at_browser_close())
        self.client.post(reverse("logout"))
        self.send_login("u@example.com", remember="on")
        self.assertFalse(self.client.session.get_expire_at_browser_close())

    def test_logout(self):
        self.make_finished_user("u@example.com")
        self.send_login("u@example.com")
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.assertRedirects(self.client.post(reverse("logout")), reverse("login"))
        response = self.client.get(reverse("overview"))
        self.assertRedirects(response, reverse("login") + "?next=/overview/")

    def test_each_role_only_opens_its_own_pages(self):
        self.make_finished_user("u@example.com")
        self.make_dietitian("d@example.com", "approved")
        self.make_user("a@example.com", "admin")
        own_page = {
            "u@example.com": "overview",
            "d@example.com": "dietitian_dashboard",
            "a@example.com": "admin_dashboard",
        }
        for email, own in own_page.items():
            self.send_login(email)
            for page in own_page.values():
                response = self.client.get(reverse(page))
                if page == own:
                    self.assertEqual(response.status_code, 200)
                else:
                    self.assertRedirects(response, reverse(own))
            self.client.post(reverse("logout"))


# Tests for the profile setup and dietitian approval.
class ProfileAndApprovalTests(AccountTestCase):

    def test_profile_setup_saves_all_three_steps(self):
        self.send_register("user")
        response = self.client.post(reverse("profile_step_1"), {
            "date_of_birth": "2001-05-20", "sex": "male", "height_cm": "175.5", "weight_kg": "70",
        })
        self.assertRedirects(response, reverse("profile_step_2"))
        response = self.client.post(reverse("profile_step_2"), {
            "activity_level": "moderate", "eating_style": "omnivore", "meals_per_day": "3",
        })
        self.assertRedirects(response, reverse("profile_step_3"))
        response = self.client.post(reverse("profile_step_3"), {
            "primary_goal": "maintain", "focus_water": "on",
        })
        self.assertRedirects(response, reverse("overview"))

        profile = Profile.objects.get()
        self.assertEqual(str(profile.height_cm), "175.5")
        self.assertTrue(profile.focus_water)
        self.assertFalse(profile.focus_track_meals)
        # The saved answers are shown when the user goes back.
        self.assertContains(self.client.get(reverse("profile_step_1")), 'value="2001-05-20"')
        self.assertContains(self.client.get(reverse("profile_step_1")), 'value="175.5"')

    def test_bad_profile_answers_are_rejected(self):
        self.send_register("user")
        good = {"date_of_birth": "2001-05-20", "sex": "male", "height_cm": "175", "weight_kg": "70"}
        for changes in [{"date_of_birth": "2999-01-01"}, {"date_of_birth": "0001-01-01"}, {"height_cm": "999"},
                        {"height_cm": "1"}, {"weight_kg": "1"}, {"weight_kg": ""}, {"sex": "x"}]:
            response = self.client.post(reverse("profile_step_1"), {**good, **changes})
            self.assertContains(response, "application-message")

    def test_save_and_exit_keeps_answers_and_login_continues(self):
        self.send_register("user")
        response = self.client.post(reverse("profile_step_1"), {
            "height_cm": "160", "date_of_birth": "", "weight_kg": "", "save_and_exit": "",
        })
        self.assertRedirects(response, reverse("home"))
        self.assertEqual(Profile.objects.get().height_cm, 160)
        self.client.post(reverse("logout"))
        self.assertRedirects(self.send_login("new@example.com"), reverse("profile_step_1"))

    def test_only_admin_can_approve(self):
        dietitian = self.make_dietitian("d@example.com", "pending")
        DietitianProfile.objects.update(specialty="Sports")
        self.make_finished_user("u@example.com")
        self.make_user("a@example.com", "admin")
        url = reverse("review_dietitian", args=[dietitian.id])

        self.client.post(url, {"decision": "approved"})
        self.send_login("u@example.com")
        self.client.post(url, {"decision": "approved"})
        dietitian.refresh_from_db()
        self.assertEqual(dietitian.status, "pending")

        self.client.post(reverse("logout"))
        self.send_login("a@example.com")
        self.client.post(url, {"decision": "approved"})
        dietitian.refresh_from_db()
        self.assertEqual(dietitian.status, "approved")
        self.assertContains(self.client.get(reverse("admin_dashboard")), "No pending requests.")

    def test_setup_weight_is_the_first_weight_entry(self):
        self.send_register("user")
        self.client.post(reverse("profile_step_1"), {"height_cm": "160", "save_and_exit": ""})
        self.assertEqual(WeightEntry.objects.count(), 0)
        answers = {"date_of_birth": "2001-05-20", "sex": "male", "height_cm": "175", "weight_kg": "70"}
        self.client.post(reverse("profile_step_1"), answers)
        entry = WeightEntry.objects.get()
        self.assertEqual((entry.date, entry.weight_kg), (timezone.localdate(), 70))
        # Going back without changing the weight does not touch the history.
        WeightEntry.objects.update(weight_kg=71)
        self.client.post(reverse("profile_step_1"), answers)
        self.assertEqual(WeightEntry.objects.get().weight_kg, 71)


# Tests for the application of a dietitian: sign up, details, approval and login.
class DietitianApplicationTests(AccountTestCase):

    def setUp(self):
        self.details_page = reverse("apply_dietitian")
        self.status_page = reverse("application_status")

    # Send the application details form.
    def send_details(self, **changes):
        details = {"specialty": "Sports", "experience_years": "4", "institution": "DU"}
        return self.client.post(self.details_page, {**details, **changes})

    def test_whole_flow(self):
        # The link on the login page opens the "Dietitian" tab.
        link = reverse("register") + "?type=dietitian"
        self.assertContains(self.client.get(reverse("login")), f'href="{link}"')
        self.assertTrue(self.client.get(link).context["is_dietitian"])
        self.assertFalse(self.client.get(reverse("register")).context["is_dietitian"])

        # Sign up, fill in the details and wait.
        self.assertRedirects(self.send_register("dietitian"), self.details_page)
        self.assertRedirects(self.send_details(), self.status_page)
        self.assertContains(self.client.get(self.status_page), "Awaiting Verification")
        profile = DietitianProfile.objects.get()
        self.assertEqual(
            (profile.specialty, profile.experience_years, profile.institution), ("Sports", 4, "DU")
        )
        self.assertRedirects(self.send_login("new@example.com"), self.status_page)
        self.assertNotIn("_auth_user_id", self.client.session)

        # The admin sees and approves the dietitian.
        admin = Client()
        admin.force_login(self.make_user("a@example.com", "admin"))
        page = admin.get(reverse("admin_dashboard"))
        self.assertEqual(page.context["pending_count"], 1)
        self.assertContains(page, "Sports | 4 yrs experience")
        admin.post(reverse("review_dietitian", args=[profile.id]), {"decision": "approved"})

        # Now the dietitian can log in.
        self.assertContains(self.client.get(self.status_page), "verified!")
        self.assertRedirects(self.send_login("new@example.com"), reverse("dietitian_dashboard"))

    def test_leaving_after_sign_up_and_coming_back_later(self):
        self.send_register("dietitian")
        # Opening the status page without details leads to the details page.
        self.assertRedirects(self.client.get(self.status_page), self.details_page)

        # The admin does not see the dietitian yet, and cannot approve or reject.
        admin = Client()
        admin.force_login(self.make_user("a@example.com", "admin"))
        page = admin.get(reverse("admin_dashboard"))
        self.assertEqual((page.context["pending_count"], len(page.context["waiting"])), (0, 0))
        profile = DietitianProfile.objects.get()
        for decision in ["approved", "rejected"]:
            response = admin.post(
                reverse("review_dietitian", args=[profile.id]), {"decision": decision}
            )
            self.assertEqual(response.status_code, 404)
        profile.refresh_from_db()
        self.assertEqual(profile.status, "pending")

        # Later, in another browser, signing in leads to the details page.
        self.client = Client()
        self.assertRedirects(self.client.get(self.details_page), self.status_page, target_status_code=302)
        response = self.send_login("new@example.com")
        self.assertRedirects(response, self.status_page, target_status_code=302)
        self.assertRedirects(self.client.get(self.status_page), self.details_page)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.send_details()
        self.assertEqual(admin.get(reverse("admin_dashboard")).context["pending_count"], 1)

    def test_bad_details_are_not_saved(self):
        self.send_register("dietitian")
        for changes in [{"specialty": " "}, {"experience_years": "-1"}, {"experience_years": "81"},
                        {"experience_years": ""}, {"institution": ""}]:
            self.assertContains(self.send_details(**changes), "application-message")
        self.assertEqual(DietitianProfile.objects.get().specialty, "")
        # The answers stay in the form.
        self.assertContains(self.send_details(institution=""), 'value="Sports"')

    def test_other_people_cannot_open_or_save_details(self):
        waiting = self.make_dietitian("d@example.com", "pending")
        self.make_dietitian("ok@example.com", "approved")
        self.make_finished_user("u@example.com")
        self.make_user("a@example.com", "admin")
        # Where everybody ends: a visitor first, and then the accounts after logging in.
        last_pages = [
            (None, reverse("login")),
            ("u@example.com", reverse("overview")),
            ("a@example.com", reverse("admin_dashboard")),
            ("ok@example.com", self.status_page),
        ]
        for email, last_page in last_pages:
            self.client = Client()
            if email:
                self.send_login(email)
            for response in [self.client.get(self.details_page), self.send_details()]:
                self.assertRedirects(response, self.status_page, fetch_redirect_response=False)
            response = self.client.get(self.details_page, follow=True)
            self.assertEqual(response.redirect_chain[-1][0], last_page)
        # A wrong password does not open the page of the waiting dietitian.
        self.client = Client()
        self.send_login("d@example.com", "wrong")
        self.send_details()
        waiting.refresh_from_db()
        self.assertEqual(waiting.specialty, "")
        self.assertFalse(DietitianProfile.objects.exclude(specialty="").exists())

    def test_waiting_dietitian_only_saves_own_details(self):
        other = self.make_dietitian("d@example.com", "pending")
        self.send_register("dietitian")
        self.send_details(user=other.user_id, status="approved", email="d@example.com")
        other.refresh_from_db()
        self.assertEqual(other.specialty, "")
        own = DietitianProfile.objects.get(user__email="new@example.com")
        self.assertEqual((own.specialty, own.status), ("Sports", "pending"))

    def test_details_cannot_change_after_the_decision(self):
        self.send_register("dietitian")
        for status in ["approved", "rejected"]:
            DietitianProfile.objects.update(status=status)
            self.send_details()
            self.assertEqual(DietitianProfile.objects.get().specialty, "")

    def test_rejected_dietitian(self):
        self.send_register("dietitian")
        self.send_details()
        DietitianProfile.objects.update(status="rejected")
        self.assertRedirects(self.client.get(self.status_page), reverse("login"))
        response = self.client.get(self.details_page, follow=True)
        self.assertEqual(response.redirect_chain[-1][0], reverse("login"))
        self.assertContains(self.send_login("new@example.com"), "was not approved")
        self.assertNotContains(self.send_login("new@example.com", "wrong"), "was not approved")
        self.assertNotIn("_auth_user_id", self.client.session)


# Tests for changing the password.
class ChangePasswordTests(AccountTestCase):

    # Send the change password form.
    def send(self, old=PASSWORD, new="Blue-Carrot-77", confirm="Blue-Carrot-77"):
        return self.client.post(reverse("change_password"), {
            "old_password": old, "new_password1": new, "new_password2": confirm,
        }, follow=True)

    def test_every_role_can_change_the_password(self):
        people = [
            (self.make_finished_user("u@test.com"), "overview"),
            (self.make_dietitian("d@test.com", "approved").user, "dietitian_dashboard"),
            (self.make_user("a@test.com", "admin"), "admin_dashboard"),
        ]
        for person, start_page in people:
            self.client.force_login(person)
            self.assertContains(self.send(), "Your password is changed.")
            # The person is still logged in.
            self.assertEqual(self.client.get(reverse(start_page)).status_code, 200)
            self.client.logout()
            # The old password stops working and the new one works.
            self.assertContains(self.send_login(person.email), "not correct")
            response = self.send_login(person.email, "Blue-Carrot-77")
            self.assertRedirects(response, reverse(start_page))
            self.client.logout()

    def test_wrong_passwords_are_refused(self):
        user = self.make_finished_user("u@test.com")
        admin = self.make_user("a@test.com", "admin")
        for person in [user, admin]:
            self.client.force_login(person)
            self.assertContains(self.send(old="wrong"), "Your old password was entered incorrectly")
            self.assertContains(self.send(confirm="other"), "didn’t match")
            self.assertContains(self.send(new="123", confirm="123"), "too short")
            person.refresh_from_db()
            self.assertTrue(person.check_password(PASSWORD))

    def test_users_change_it_on_the_profile_page(self):
        self.client.force_login(self.make_finished_user("u@test.com"))
        self.assertRedirects(
            self.client.get(reverse("change_password")),
            reverse("user_profile") + "#change-password",
        )

    def test_visitors_must_log_in(self):
        self.assertIn(reverse("login"), self.client.get(reverse("change_password")).url)

    def test_dashboards_link_to_the_password_page(self):
        for person, page in [
            (self.make_dietitian("d@test.com", "approved").user, "dietitian_dashboard"),
            (self.make_user("a@test.com", "admin"), "admin_dashboard"),
        ]:
            self.client.force_login(person)
            self.assertContains(self.client.get(reverse(page)), f'href="{reverse("change_password")}"')


# Tests for the "Forgot password" pages. During tests, Django keeps emails in mail.outbox.
class ForgotPasswordTests(AccountTestCase):

    # Ask for a reset link.
    def ask(self, email):
        return self.client.post(reverse("password_reset"), {"email": email}, follow=True)

    # Return the link that is written in the newest email.
    def get_link(self):
        for line in mail.outbox[-1].body.splitlines():
            if line.startswith("http://testserver"):
                return line.replace("http://testserver", "")

    # Open the link and send the new password.
    def choose_password(self, link, new="Blue-Carrot-77", confirm="Blue-Carrot-77"):
        page = self.client.get(link, follow=True)
        address = page.redirect_chain[-1][0] if page.redirect_chain else link
        return self.client.post(
            address, {"new_password1": new, "new_password2": confirm}, follow=True
        )

    def test_login_page_links_to_forgot_password(self):
        self.assertContains(self.client.get(reverse("login")), f'href="{reverse("password_reset")}"')

    def test_every_role_can_reset_the_password(self):
        people = [
            (self.make_finished_user("u@test.com"), "overview"),
            (self.make_dietitian("d@test.com", "approved").user, "dietitian_dashboard"),
            (self.make_user("a@test.com", "admin"), "admin_dashboard"),
        ]
        for person, start_page in people:
            self.ask(person.email.upper())
            self.assertEqual(mail.outbox[-1].to, [person.email])
            response = self.choose_password(self.get_link())
            self.assertContains(response, "Your password is changed.")
            self.assertContains(self.send_login(person.email), "not correct")
            response = self.send_login(person.email, "Blue-Carrot-77")
            self.assertRedirects(response, reverse(start_page))
            self.client.logout()

    def test_same_message_with_and_without_an_account(self):
        self.make_finished_user("u@test.com")
        removed = self.make_finished_user("removed@test.com")
        removed.is_active = False
        removed.save()
        real = self.ask("u@test.com")
        self.assertEqual(len(mail.outbox), 1)
        for email in ["nobody@test.com", "removed@test.com"]:
            other = self.ask(email)
            self.assertEqual(other.redirect_chain, real.redirect_chain)
            self.assertEqual(other.content, real.content)
        # Only the real, active account got an email.
        self.assertEqual(len(mail.outbox), 1)

    def test_link_works_only_once(self):
        self.make_finished_user("u@test.com")
        self.ask("u@test.com")
        link = self.get_link()
        self.choose_password(link)
        self.assertContains(self.client.get(link, follow=True), "This link does not work.")

    def test_wrong_link_does_not_work(self):
        user = self.make_finished_user("u@test.com")
        link = reverse("password_reset_confirm", args=["MQ", "wrong-token"])
        self.assertContains(self.client.get(link), "This link does not work.")
        self.choose_password(link)
        user.refresh_from_db()
        self.assertTrue(user.check_password(PASSWORD))

    @override_settings(PASSWORD_RESET_TIMEOUT=-1)
    def test_old_link_does_not_work(self):
        self.make_finished_user("u@test.com")
        self.ask("u@test.com")
        self.assertContains(self.client.get(self.get_link()), "This link does not work.")

    def test_bad_new_passwords_are_refused(self):
        user = self.make_finished_user("u@test.com")
        self.ask("u@test.com")
        link = self.get_link()
        self.assertContains(self.choose_password(link, confirm="other"), "didn’t match")
        self.assertContains(self.choose_password(link, "123", "123"), "too short")
        user.refresh_from_db()
        self.assertTrue(user.check_password(PASSWORD))


# Tests for the Contact, Terms and Privacy pages.
class PublicPageTests(AccountTestCase):

    def test_links_open_real_pages(self):
        self.assertContains(self.client.get(reverse("home")), reverse("contact"))
        page = self.client.get(reverse("register"))
        for name in ["terms", "privacy"]:
            self.assertContains(page, reverse(name))
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    def test_admin_reads_and_deletes_a_contact_message(self):
        data = {"name": "Ana", "email": "ana@test.com", "text": "<b>Hello</b>"}
        page = self.client.post(reverse("contact"), data, follow=True)
        self.assertContains(page, "Your message was sent")
        for changes in [{"name": ""}, {"email": "wrong"}, {"text": ""}, {"text": "a" * 2001}]:
            self.assertContains(self.client.post(reverse("contact"), {**data, **changes}), "application-message")
        message = ContactMessage.objects.get()
        url = reverse("delete_contact_message", args=[message.id])

        self.client.force_login(self.make_finished_user("u@test.com"))
        self.assertEqual(self.client.post(url).status_code, 302)
        self.assertEqual(ContactMessage.objects.count(), 1)
        self.client.force_login(self.make_user("a@test.com", "admin"))
        self.assertContains(self.client.get(reverse("admin_dashboard")), "&lt;b&gt;Hello&lt;/b&gt;")
        self.client.post(url)
        self.assertEqual(ContactMessage.objects.count(), 0)
