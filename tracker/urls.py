from django.contrib.auth import views as auth_views
from django.urls import path

from .views import (
    account_views,
    admin_views,
    dietitian_views,
    message_views,
    user_views,
)

urlpatterns = [
    # ---------- ACCOUNTS: views/account_views.py ----------

    # Public pages
    path("", account_views.home, name="home"),
    path("register/", account_views.register, name="register"),
    path("login/", account_views.login_page, name="login"),
    path("logout/", account_views.logout_page, name="logout"),

    # Forgot password. These class-based views are part of Django. We use them because
    # they already make safe reset links that work only once and stop working after 3 days.
    path("forgot-password/", auth_views.PasswordResetView.as_view(
        template_name="tracker/accounts/password_reset.html",
        email_template_name="tracker/accounts/password_reset_email.txt",
    ), name="password_reset"),
    path("forgot-password/sent/", auth_views.PasswordResetDoneView.as_view(
        template_name="tracker/accounts/password_reset_sent.html",
    ), name="password_reset_done"),
    path("forgot-password/<uidb64>/<token>/", auth_views.PasswordResetConfirmView.as_view(
        template_name="tracker/accounts/password_reset_new.html",
    ), name="password_reset_confirm"),
    path("forgot-password/finished/", auth_views.PasswordResetCompleteView.as_view(
        template_name="tracker/accounts/password_reset_finished.html",
    ), name="password_reset_complete"),

    # Dietitian application
    path("dietitian/apply/", account_views.apply_dietitian, name="apply_dietitian"),
    path("dietitian/application-status/", account_views.application_status, name="application_status"),

    # Profile setup
    path("profile/step-1/", account_views.profile_step_1, name="profile_step_1"),
    path("profile/step-2/", account_views.profile_step_2, name="profile_step_2"),
    path("profile/step-3/", account_views.profile_step_3, name="profile_step_3"),

    # Change password (all roles)
    path("change-password/", account_views.change_password, name="change_password"),

    # ---------- USER: views/user_views.py ----------

    # User dashboard
    path("overview/", user_views.overview, name="overview"),

    # Meals
    path("meals/", user_views.meals, name="meals"),
    path("meals/<int:meal_id>/edit/", user_views.edit_meal, name="edit_meal"),
    path("meals/<int:meal_id>/delete/", user_views.delete_meal, name="delete_meal"),
    path("foods/<int:food_id>/favorite/", user_views.change_favorite, name="change_favorite"),

    # Daily habits
    path("habits/", user_views.habits, name="habits"),
    path("habits/water/", user_views.add_water, name="add_water"),
    path("habits/water/<int:entry_id>/delete/", user_views.delete_water, name="delete_water"),
    path("habits/sleep/", user_views.save_sleep, name="save_sleep"),
    path("habits/sleep-goal/", user_views.save_sleep_goal, name="save_sleep_goal"),
    path("habits/weight/", user_views.save_weight, name="save_weight"),

    # Meal plans and recipes
    path("meal-plans/", user_views.meal_plans, name="meal_plans"),
    path("recipes/", user_views.recipes_guides, name="recipes_guides"),

    # Search
    path("search/", user_views.search, name="search"),

    # Notifications
    path("notifications/read/", user_views.mark_notifications_read, name="mark_notifications_read"),

    # My dietitian and the user's own profile
    path("my-dietitian/", user_views.my_dietitian, name="my_dietitian"),
    path("my-profile/", user_views.user_profile, name="user_profile"),
    path("my-profile/personal/", user_views.save_personal_details, name="save_personal_details"),
    path("my-profile/health/", user_views.save_health_profile, name="save_health_profile"),
    path("my-profile/preferences/", user_views.save_preferences, name="save_preferences"),

    # ---------- DIETITIAN: views/dietitian_views.py ----------

    # Dietitian workspace
    path("dietitian/dashboard/", dietitian_views.dietitian_dashboard, name="dietitian_dashboard"),
    path("dietitian/clients/", dietitian_views.clients, name="clients"),
    path("dietitian/clients/<int:client_id>/", dietitian_views.client_details, name="client_details"),
    path("dietitian/clients/<int:client_id>/limit/", dietitian_views.save_calorie_limit, name="save_calorie_limit"),
    path("dietitian/meal-plans/", dietitian_views.dietitian_meal_plans, name="dietitian_meal_plans"),
    path("dietitian/meal-plans/<int:client_id>/", dietitian_views.plan_builder, name="plan_builder"),
    path("dietitian/resources/", dietitian_views.resources, name="resources"),

    # ---------- ADMIN: views/admin_views.py ----------

    # Admin
    path("admin/", admin_views.admin_dashboard, name="admin_dashboard"),
    path("admin/users/add/", admin_views.add_user, name="add_user"),
    path("admin/users/<int:user_id>/status/", admin_views.change_user_status, name="change_user_status"),
    path("admin/foods/add/", admin_views.add_food, name="add_food"),
    path("admin/foods/<int:food_id>/delete/", admin_views.delete_food, name="delete_food"),
    path("admin/users/<int:user_id>/dietitian/", admin_views.assign_dietitian, name="assign_dietitian"),
    path("admin/dietitians/<int:dietitian_id>/review/", admin_views.review_dietitian, name="review_dietitian"),

    # ---------- MESSAGES: views/message_views.py ----------

    # Messages. Sending and checking for new ones is used by both the client and the dietitian.
    path("messages/", message_views.client_messages, name="client_messages"),
    path("messages/<int:person_id>/send/", message_views.send_message, name="send_message"),
    path("messages/<int:person_id>/new/", message_views.new_messages, name="new_messages"),
    path("dietitian/messages/", message_views.dietitian_messages, name="dietitian_messages"),
    path("dietitian/messages/<int:client_id>/", message_views.dietitian_conversation, name="dietitian_conversation"),
]
