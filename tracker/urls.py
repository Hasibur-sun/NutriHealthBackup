from django.contrib.auth import views as auth_views
from django.urls import path

from .admin_panel import account_views, admin_views
from .dietitian import dietitian_views, message_views
from .user_food import user_food_views
from .user_health import user_health_views

urlpatterns = [
    # ---------- ACCOUNTS: admin_panel/account_views.py ----------

    # Public pages
    path("", account_views.home, name="home"),
    path("contact/", account_views.contact, name="contact"),
    path("terms/", account_views.terms, name="terms"),
    path("privacy/", account_views.privacy, name="privacy"),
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

    # ---------- USER, FOOD PAGES: user_food/user_food_views.py ----------

    # User dashboard
    path("overview/", user_food_views.overview, name="overview"),

    # Meals
    path("meals/", user_food_views.meals, name="meals"),
    path("meals/<int:meal_id>/edit/", user_food_views.edit_meal, name="edit_meal"),
    path("meals/<int:meal_id>/delete/", user_food_views.delete_meal, name="delete_meal"),
    path("foods/add/", user_food_views.add_own_food, name="add_own_food"),
    path("foods/<int:food_id>/favorite/", user_food_views.change_favorite, name="change_favorite"),

    # Meal plans and recipes
    path("meal-plans/", user_food_views.meal_plans, name="meal_plans"),
    path("recipes/", user_food_views.recipes_guides, name="recipes_guides"),

    # Search
    path("search/", user_food_views.search, name="search"),

    # ---------- USER, HEALTH PAGES: user_health/user_health_views.py ----------

    # Daily habits
    path("habits/", user_health_views.habits, name="habits"),
    path("habits/water/", user_health_views.add_water, name="add_water"),
    path("habits/water/<int:entry_id>/delete/", user_health_views.delete_water, name="delete_water"),
    path("habits/sleep/", user_health_views.save_sleep, name="save_sleep"),
    path("habits/sleep-goal/", user_health_views.save_sleep_goal, name="save_sleep_goal"),
    path("habits/weight/", user_health_views.save_weight, name="save_weight"),

    # Notifications
    path("notifications/read/", user_health_views.mark_notifications_read, name="mark_notifications_read"),

    # My dietitian and the user's own profile
    path("my-dietitian/", user_health_views.my_dietitian, name="my_dietitian"),
    path("my-dietitian/<int:dietitian_id>/select/", user_health_views.select_dietitian, name="select_dietitian"),
    path("my-profile/", user_health_views.user_profile, name="user_profile"),
    path("my-profile/personal/", user_health_views.save_personal_details, name="save_personal_details"),
    path("my-profile/health/", user_health_views.save_health_profile, name="save_health_profile"),
    path("my-profile/preferences/", user_health_views.save_preferences, name="save_preferences"),
    path("my-profile/photo/", user_health_views.save_photo, name="save_photo"),
    path("photos/<int:user_id>/", user_health_views.profile_photo, name="profile_photo"),

    # ---------- DIETITIAN: dietitian/dietitian_views.py ----------

    # Dietitian workspace
    path("dietitian/dashboard/", dietitian_views.dietitian_dashboard, name="dietitian_dashboard"),
    path("dietitian/clients/", dietitian_views.clients, name="clients"),
    path("dietitian/clients/<int:client_id>/", dietitian_views.client_details, name="client_details"),
    path("dietitian/clients/<int:client_id>/limit/", dietitian_views.save_calorie_limit, name="save_calorie_limit"),
    path("dietitian/meal-plans/", dietitian_views.dietitian_meal_plans, name="dietitian_meal_plans"),
    path("dietitian/meal-plans/<int:client_id>/", dietitian_views.plan_builder, name="plan_builder"),
    path("dietitian/resources/", dietitian_views.resources, name="resources"),
    path("dietitian/resources/guides/add/", dietitian_views.add_guide, name="add_guide"),
    path("guides/<int:guide_id>/", dietitian_views.guide_file, name="guide_file"),

    # ---------- ADMIN: admin_panel/admin_views.py ----------

    # Admin
    path("admin/", admin_views.admin_dashboard, name="admin_dashboard"),
    path("admin/users/add/", admin_views.add_user, name="add_user"),
    path("admin/users/<int:user_id>/status/", admin_views.change_user_status, name="change_user_status"),
    path("admin/foods/add/", admin_views.add_food, name="add_food"),
    path("admin/foods/<int:food_id>/edit/", admin_views.edit_food, name="edit_food"),
    path("admin/foods/<int:food_id>/delete/", admin_views.delete_food, name="delete_food"),
    path("admin/users/<int:user_id>/dietitian/", admin_views.assign_dietitian, name="assign_dietitian"),
    path("admin/dietitians/<int:user_id>/status/", admin_views.change_dietitian_status, name="change_dietitian_status"),
    path("admin/dietitians/<int:dietitian_id>/review/", admin_views.review_dietitian, name="review_dietitian"),
    path("admin/reports/download/", admin_views.download_report, name="download_report"),
    path("admin/contact/<int:message_id>/delete/", admin_views.delete_contact_message, name="delete_contact_message"),

    # ---------- MESSAGES: dietitian/message_views.py ----------

    # Messages. Sending and checking for new ones is used by both the client and the dietitian.
    path("messages/", message_views.client_messages, name="client_messages"),
    path("messages/<int:person_id>/send/", message_views.send_message, name="send_message"),
    path("messages/<int:person_id>/new/", message_views.new_messages, name="new_messages"),
    path("messages/files/<int:message_id>/", message_views.message_file, name="message_file"),
    path("dietitian/messages/", message_views.dietitian_messages, name="dietitian_messages"),
    path("dietitian/messages/<int:client_id>/", message_views.dietitian_conversation, name="dietitian_conversation"),
]
