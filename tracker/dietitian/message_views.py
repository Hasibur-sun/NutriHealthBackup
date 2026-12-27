from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .chat import (
    PAGE_SIZE,
    add_dates,
    count_unread,
    get_client_conversations,
    get_conversation,
    get_dietitian_conversations,
    get_name,
    mark_as_read,
)
from .clients import get_client_info
from .message_forms import MessageForm
from ..models import Message
from ..shared.notifications import add_notification
from ..shared.common import (
    get_own_client,
    get_start_page,
    is_ready_dietitian,
    is_ready_user,
    remember_errors,
)

# Messages between a client and their dietitian. Both roles use this file.


# ---------- Messages (clients and their dietitian) ----------

# Return the other person of a conversation, or "404 not found" if it is not allowed.
# A client may only write to the assigned dietitian, a dietitian only to own clients.
def get_chat_partner(user, person_id):
    if is_ready_dietitian(user):
        return get_own_client(user, person_id).user
    if is_ready_user(user) and user.profile.dietitian_id == person_id:
        return user.profile.dietitian
    raise Http404("This conversation does not exist.")


# Collect what the message templates need. partner is None if there is nobody to write to.
def get_chat_context(request, partner, chat_messages):
    if request.user.role == "dietitian":
        conversations = get_dietitian_conversations(request.user)
    else:
        conversations = get_client_conversations(request.user)
    return {
        "active_page": "messages",
        "today": timezone.localdate(),
        "partner": partner,
        "partner_name": get_name(partner) if partner else "",
        "chat_messages": chat_messages,
        "last_id": chat_messages[-1].id if chat_messages else 0,
        "conversations": conversations,
        "unread_count": count_unread(request.user),
    }


# Show the client's conversation with the assigned dietitian.
@login_required
def client_messages(request):
    if not is_ready_user(request.user):
        return redirect(get_start_page(request.user))
    dietitian = request.user.profile.dietitian
    chat_messages = []
    has_earlier = False
    if dietitian:
        chat_messages = list(get_conversation(request.user, dietitian))
        # Show only the newest messages, unless the user asked for all of them.
        if len(chat_messages) > PAGE_SIZE and "all" not in request.GET:
            has_earlier = True
            chat_messages = chat_messages[-PAGE_SIZE:]
        mark_as_read(request.user, dietitian)
    context = get_chat_context(request, dietitian, add_dates(chat_messages))
    context["search_text"] = "Search conversations"
    context["has_earlier"] = has_earlier
    return render(request, "tracker/user/client_messages.html", context)


# Open the first conversation in the list of the dietitian.
@login_required
def dietitian_messages(request):
    if not is_ready_dietitian(request.user):
        return redirect(get_start_page(request.user))
    conversations = get_dietitian_conversations(request.user)
    if conversations:
        return redirect("dietitian_conversation", conversations[0]["user"].id)
    # There are no clients yet, so show the empty page.
    context = get_chat_context(request, None, [])
    return render(request, "tracker/dietitian/messages.html", context)


# Show the dietitian's conversation with one client.
@login_required
def dietitian_conversation(request, client_id):
    if not is_ready_dietitian(request.user):
        return redirect(get_start_page(request.user))
    profile = get_own_client(request.user, client_id)
    chat_messages = list(get_conversation(request.user, profile.user))
    mark_as_read(request.user, profile.user)
    context = get_chat_context(request, profile.user, add_dates(chat_messages))
    context["client"] = get_client_info(profile)
    context["categories"] = Message.CATEGORY_CHOICES
    return render(request, "tracker/dietitian/messages.html", context)


# Save a message, then go back to the conversation.
@login_required
@require_POST
def send_message(request, person_id):
    partner = get_chat_partner(request.user, person_id)
    form = MessageForm(request.POST, request.FILES)
    if form.is_valid():
        message = form.save(commit=False)
        message.sender = request.user
        message.receiver = partner
        # Only a dietitian can send a recommendation.
        if request.user.role != "dietitian":
            message.category = ""
        if message.file:
            message.file_name = request.FILES["file"].name
        message.save()
        # Dietitians have no notifications. They see the unread number in the sidebar.
        if partner.role == "user":
            add_notification(
                partner,
                f"{get_name(request.user)} sent you a message.",
                reverse("client_messages"),
            )
    else:
        remember_errors(request, form)
    if request.user.role == "dietitian":
        address = reverse("dietitian_conversation", args=[person_id])
    else:
        address = reverse("client_messages")
    return redirect(address + "#message-form")


# Download the file of a message. Only the two people of the conversation can do this,
# and only while the client still has this dietitian.
@login_required
def message_file(request, message_id):
    message = get_object_or_404(Message.objects.exclude(file=""), id=message_id)
    if request.user.id == message.sender_id:
        get_chat_partner(request.user, message.receiver_id)
    elif request.user.id == message.receiver_id:
        get_chat_partner(request.user, message.sender_id)
    else:
        raise Http404("This file does not exist.")
    return FileResponse(message.file.open(), as_attachment=True, filename=message.file_name)


# Return the messages after ?after=ID as JSON. messages.js asks for this every 5 seconds.
@login_required
def new_messages(request, person_id):
    partner = get_chat_partner(request.user, person_id)
    after = request.GET.get("after", "")
    after_id = int(after) if after.isdecimal() else 0
    conversation = get_conversation(request.user, partner)
    chat_messages = list(conversation.filter(id__gt=after_id))
    previous = conversation.filter(id__lte=after_id).last()
    mark_as_read(request.user, partner)

    # The page and this answer use the same small templates, so they look the same.
    context = get_chat_context(request, partner, add_dates(chat_messages, previous))
    folder = "tracker/includes/"
    page = "dietitian" if request.user.role == "dietitian" else "client"
    return JsonResponse({
        "last_id": context["last_id"],
        "messages_html": render_to_string(f"{folder}{page}_message_items.html", context, request),
        "conversations_html": render_to_string(f"{folder}{page}_conversations.html", context, request),
        "unread_total": context["unread_count"],
    })
