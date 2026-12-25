from django.urls import reverse

from ..models import Message
from .base import AccountTestCase

# Tests for the messages between a client and a dietitian.


# Tests for the messages between a dietitian and a client.
class MessageTests(AccountTestCase):

    # A dietitian with two clients, and another dietitian with one client.
    def setUp(self):
        self.dietitian = self.make_dietitian("d1@test.com", "approved").user
        self.other_dietitian = self.make_dietitian("d2@test.com", "approved").user
        self.ana = self.make_client("ana@test.com", self.dietitian)
        self.bob = self.make_client("bob@test.com", self.dietitian)
        self.eve = self.make_client("eve@test.com", self.other_dietitian)

    # Create a finished user who is assigned to a dietitian.
    def make_client(self, email, dietitian):
        user = self.make_finished_user(email)
        user.profile.dietitian = dietitian
        user.profile.save()
        return user

    # Log in as one person and send a message to another person.
    def send(self, sender, receiver, text="Hello", **extra):
        self.client.force_login(sender)
        return self.client.post(
            reverse("send_message", args=[receiver.id]), {"text": text, **extra}
        )

    # Log in as one person and ask for the messages after an ID.
    def check(self, person, other, after=0):
        self.client.force_login(person)
        return self.client.get(reverse("new_messages", args=[other.id]), {"after": after})

    def test_client_and_dietitian_can_write_to_each_other(self):
        self.assertRedirects(
            self.send(self.ana, self.dietitian, "Can I eat rice?"),
            reverse("client_messages") + "#message-form", fetch_redirect_response=False,
        )
        self.client.force_login(self.dietitian)
        page = reverse("dietitian_conversation", args=[self.ana.id])
        self.assertContains(self.client.get(page), "Can I eat rice?")
        self.assertRedirects(
            self.send(self.dietitian, self.ana, "Yes, one cup."),
            page + "#message-form", fetch_redirect_response=False,
        )
        self.client.force_login(self.ana)
        self.assertContains(self.client.get(reverse("client_messages")), "Yes, one cup.")

    def test_nobody_can_use_the_conversation_of_other_people(self):
        self.send(self.ana, self.dietitian, "Private text")
        pairs = [
            (self.ana, self.other_dietitian), (self.ana, self.bob), (self.ana, self.ana),
            (self.eve, self.dietitian), (self.other_dietitian, self.ana),
            (self.dietitian, self.eve), (self.make_user("boss@test.com", "admin"), self.ana),
        ]
        for person, other in pairs:
            self.assertEqual(self.send(person, other).status_code, 404)
            self.assertEqual(self.check(person, other).status_code, 404)
        self.assertEqual(Message.objects.count(), 1)
        self.client.force_login(self.other_dietitian)
        response = self.client.get(reverse("dietitian_conversation", args=[self.ana.id]))
        self.assertEqual(response.status_code, 404)

    def test_pages_need_the_right_role(self):
        for page in ["client_messages", "dietitian_messages"]:
            self.client.logout()
            self.assertIn(reverse("login"), self.client.get(reverse(page)).url)
        self.client.force_login(self.ana)
        self.assertRedirects(self.client.get(reverse("dietitian_messages")), reverse("overview"))
        self.client.force_login(self.dietitian)
        self.assertRedirects(
            self.client.get(reverse("client_messages")), reverse("dietitian_dashboard")
        )
        waiting = self.make_dietitian("wait@test.com", "pending").user
        self.assertEqual(self.send(waiting, self.ana).status_code, 404)

    def test_new_messages_only_returns_newer_messages(self):
        self.send(self.ana, self.dietitian, "First")
        self.send(self.ana, self.dietitian, "Second")
        first, second = Message.objects.order_by("id")
        data = self.check(self.dietitian, self.ana, first.id).json()
        self.assertIn("Second", data["messages_html"])
        self.assertNotIn("First", data["messages_html"])
        # The date is already on the page, so it is not shown again.
        self.assertNotIn("chat-date", data["messages_html"])
        self.assertEqual(data["last_id"], second.id)
        data = self.check(self.dietitian, self.ana, second.id).json()
        self.assertEqual(data["last_id"], 0)
        self.assertNotIn("<div", data["messages_html"])
        # Wrong text in the address does not crash.
        for wrong in ["abc", "", "-1", "9" * 40]:
            self.assertEqual(self.check(self.dietitian, self.ana, wrong).status_code, 200)

    def test_unread_messages_are_counted_until_they_are_opened(self):
        self.send(self.ana, self.dietitian)
        self.send(self.bob, self.dietitian)
        self.send(self.bob, self.dietitian)
        self.client.force_login(self.dietitian)
        self.assertEqual(self.client.get(reverse("dietitian_dashboard")).context["unread_count"], 3)
        # Looking at Ana's conversation leaves the 2 messages of Bob unread.
        data = self.check(self.dietitian, self.ana).json()
        self.assertEqual(data["unread_total"], 2)
        self.assertIn('<span class="unread-count">2</span>', data["conversations_html"])
        self.client.get(reverse("dietitian_conversation", args=[self.bob.id]))
        self.assertEqual(self.client.get(reverse("clients")).context["unread_count"], 0)

    def test_reading_does_not_mark_own_messages(self):
        self.send(self.ana, self.dietitian)
        self.client.get(reverse("client_messages"))
        self.assertFalse(Message.objects.get().is_read)

    def test_html_in_a_message_is_shown_as_text(self):
        self.send(self.ana, self.dietitian, "<script>alert(1)</script>")
        data = self.check(self.dietitian, self.ana).json()
        for html in [data["messages_html"], data["conversations_html"]]:
            self.assertNotIn("<script>", html)
            self.assertIn("&lt;script&gt;", html)

    def test_empty_and_too_long_messages_are_not_saved(self):
        for text in ["", "   ", "a" * 2001]:
            self.send(self.ana, self.dietitian, text)
        self.assertEqual(Message.objects.count(), 0)
        self.assertContains(self.client.get(reverse("client_messages")), "This field is required.")
        # A new line counts as one character, like in the browser.
        self.send(self.ana, self.dietitian, "a" * 1998 + "\r\n" + "b")
        self.assertEqual(Message.objects.count(), 1)

    def test_only_a_dietitian_can_send_a_recommendation(self):
        self.send(self.dietitian, self.ana, "Drink water", category="hydration")
        self.send(self.ana, self.dietitian, "Thanks", category="diet")
        self.assertEqual(Message.objects.get(text="Thanks").category, "")
        response = self.client.get(reverse("client_messages"))
        self.assertContains(response, "Hydration recommendation")

    def test_long_conversation_shows_the_newest_messages_first(self):
        for number in range(31):
            Message.objects.create(sender=self.dietitian, receiver=self.ana, text=f"Note-{number}.")
        self.client.force_login(self.ana)
        response = self.client.get(reverse("client_messages"))
        self.assertNotContains(response, "Note-0.")
        self.assertContains(response, "Load earlier messages")
        response = self.client.get(reverse("client_messages"), {"all": "yes"})
        self.assertContains(response, "Note-0.")
        self.assertNotContains(response, "Load earlier messages")

    def test_empty_pages(self):
        self.client.force_login(self.make_finished_user("new@test.com"))
        self.assertContains(self.client.get(reverse("client_messages")), "No dietitian yet")
        self.client.force_login(self.make_dietitian("d3@test.com", "approved").user)
        response = self.client.get(reverse("dietitian_messages"))
        self.assertContains(response, "You have no clients yet")

    # After a new assignment, the new dietitian cannot read the old messages.
    def test_new_dietitian_does_not_see_old_messages(self):
        self.send(self.ana, self.dietitian, "Old secret")
        self.ana.profile.dietitian = self.other_dietitian
        self.ana.profile.save()
        self.client.force_login(self.other_dietitian)
        response = self.client.get(reverse("dietitian_conversation", args=[self.ana.id]))
        self.assertNotContains(response, "Old secret")
        self.assertEqual(self.check(self.dietitian, self.ana).status_code, 404)
        self.client.force_login(self.dietitian)
        self.assertEqual(self.client.get(reverse("dietitian_dashboard")).context["unread_count"], 0)
