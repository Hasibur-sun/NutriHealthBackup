# NutriHealth

University Web Programming project. The frontend (HTML, CSS, small inline
JavaScript) is finished; we are building the backend step by step.
Read the project files before changing anything.

## Stack
- HTML, CSS, plain JavaScript, Python, Django 5.2, SQLite.
- Do not add React, Django REST Framework, Docker or other extra libraries.

## Code rules (the student must explain this code to a teacher)
- Write simple, beginner-level code with clear names.
- Use function-based views, Django templates, Django forms and the Django ORM.
- Do not use class-based views, signals, custom managers or clever shortcuts.
- Keep functions short, with a short comment on each one saying what it does.
- Use JavaScript only where it is needed.
- Use one Django app called "tracker" unless there is a strong reason not to.

## Folders (TEAM_GUIDE.md lists the files of each teammate)
- Each of the four teammates has one folder in tracker/, with the views, forms, helpers
  (calculations and searches) and tests of that part:
  - user_food/: User 1 (overview, meals, meal plans, recipes, search)
  - user_health/: User 2 (habits, my dietitian, profile, notifications)
  - dietitian/: Dietitian (dietitian pages and all messages)
  - admin_panel/: Admin (admin page and the accounts)
- tracker/shared/: code that more than one part uses: common.py, common_forms.py,
  nutrition.py, meal_plans.py, notifications.py and base.py (the setup of all tests).
- The file names keep the name of the part, such as user_food_views.py.
- templates/tracker/: accounts/, user/, dietitian/, admin/ and includes/.
- static/css/: styles.css is for all pages; the rest is in accounts/, user/ and admin/.
  static/js/user/ is for the user pages. static/dietitian/ is for the dietitian pages.
- Shared files: tracker/shared/, models.py, urls.py and the base templates. The team is
  asked before they change.
- When a file moves or a new one is added, update TEAM_GUIDE.md.

## Project rules
- Keep the design, colours, navigation names and responsive layout.
- Move HTML into templates/ and CSS and images into static/.
- Put shared sidebars and headers in base templates.
- Use {% url %} and {% static %}, and {% csrf_token %} in every POST form.
- Use Django's built-in login and password hashing.
- Roles are user, dietitian and admin. Read the role from the database, never
  from the login page selector. Nobody can register as an admin.
- Check permissions in the views. Users see only their own data, and dietitians
  see only their own clients.
- Keep db.sqlite3, .env and the virtual environment in .gitignore.

## Design rules: THE DESIGN IS FINAL, DO NOT CHANGE IT
Every page must look exactly the same as the original frontend on desktop,
tablet and mobile.

Do not:
- change colours, fonts, spacing, sizes, layout, icons, images or animations
- edit, rewrite, rename or "clean up" the existing CSS or class names
- add Bootstrap, Tailwind or any other CSS library
- redesign, simplify, remove or reorder any section
- change headings, button text or navigation names

Only these changes are allowed:
- move files into templates/ and static/, and fix their paths
- put repeated HTML, such as the sidebar, into a base template if the page looks
  the same
- replace links with {% url %} and files with {% static %}
- add form method, name attributes and {% csrf_token %}
- replace sample data with real data inside the SAME HTML and classes
- change JavaScript only to connect it to Django

Also:
- Give Django form fields the existing classes, ids and placeholders. Do not use
  {{ form.as_p }}, because it changes the design.
- If something new must be shown, such as an error message or an empty list,
  reuse the existing styles and tell the user first.
- If a feature cannot work without a design change, STOP and ask the user.
- docs/ is the untouched original frontend. GitHub Pages shows it. Never edit it.
- After each step, compare the changed pages with docs/ at desktop,
  tablet and mobile widths, and tell the user about any visual difference.

## How to work
- Do only the step the user asks for, then stop.
- Test each step. Then say which files changed, how the user can test it, and
  how the code works in simple words.

## Decisions so far
- The original pages, CSS files and images were copied into templates/ and static/.
  The originals are only in docs/, because the GitHub Pages demo needs them.
- Users log in with their email. At registration, save the email as the username
  too, so Django's normal login works without a custom manager.
- Dietitians who are waiting are not logged in; they see the application status
  page. Only an approved dietitian can log in.
- Users who have not finished the profile setup continue it after login.
- Form inputs are written by hand in the templates (to keep the design), and the
  Django forms (the *_forms.py files) check the data.
- Errors use the existing application-message class.
- When a link in the design becomes a submit button, add the inline style already
  used in login.html, so it looks the same as the link did.
- The user asked to remove all "sample", "demo" and "preview" notes. Remove them
  from each page when it is converted. Do not show made-up numbers as real data:
  show 0 or "—" until the real data exists.
- Meals: Food, Meal and MealItem tables. The totals and targets are calculated in
  tracker/shared/nutrition.py. The meal logger JavaScript is in static/js/user/meals.js.
- Meal plans page: a meal gets a green tick when the user logged a meal of that type on that
  date (get_logged_types in nutrition.py). There is no extra table for it. The teacher asked.
- Own foods: "+ Add your own food" in the meal logger saves a Food with an owner. Only that user
  sees it. The foods of the admin have no owner. Use get_foods_for(user) to list foods.
- Each meal row has small "Edit" and "Delete" links (small-link class).
- TIME_ZONE is Asia/Dhaka, so use timezone.localdate() for "today".
- Habits: WaterEntry, SleepEntry and WeightEntry tables. The calculations are in
  tracker/user_health/habits.py. /habits/?date=2026-12-25 shows one day.
- Sleep and weight have one entry per user and date; saving again replaces it.
- The newest weight is copied to the profile, because the calorie target uses it.
- On the user pages, form errors use Django messages in a calorie-warning box.
- Clients: Profile.dietitian is the assigned dietitian. The admin sets it with the
  "Assigned Dietitian" dropdown on the admin page. Only approved dietitians count.
- CalorieLimit has one row per client and date. On a date with a limit, the limit
  replaces the calculated calorie target everywhere (see tracker/shared/nutrition.py).
- The client calculations are in tracker/dietitian/clients.py. A client of another dietitian
  gives a 404 page.
- A client without a photo has the neutral picture client.svg (Profile.get_photo_url). Clients without a published meal plan are "Pending Plan".
- Recipes and meal plans: Recipe, MealPlan (client + start date) and MealPlanItem
  (day 1-7, meal, recipe). The plan functions are in tracker/shared/meal_plans.py.
- "Save Draft" hides a plan from the client. "Review & Assign" publishes it and needs
  at least one recipe on each of the 7 days.
- The recipe form has no inputs for macros or cooking time, so these can be empty and
  the pages show "—".
- PDF guides: Guide table and add_guide. Users see them on Recipes & Guides. The first two
  guides are still fixed files in static/.
- Recipe photos use FileField, because ImageField needs the extra library Pillow. They
  are saved in media/, which is not in git.
- Uploads: the checks (type, first bytes, size) are in tracker/shared/common_forms.py. Only
  media/recipes/ has a public address. Profile photos, message files and guides open through
  views that check who is asking (profile_photo, message_file, guide_file).
- Contact page: ContactMessage table. The admin reads and deletes them under "Contact Messages"
  on the admin page. Terms and Privacy are simple pages. All three use base_password.html.
- Admin sidebar: it stays in place while the page scrolls (position: sticky in admin.css). The
  user asked for this fix, in the CSS only.
- Admin page: "Remove" makes a user inactive (is_active), and "Restore" undoes it. The
  meals and habits are kept. Dietitians do not see inactive clients.
- "Remove" on an approved dietitian also makes the account inactive, and the users of this
  dietitian become "Unassigned". "Restore" does not assign them again.
- "Remove" and "Delete" on the admin page are red (btn_danger). The teacher asked.
- "+ Add User" makes a temporary password, shown once in a message. Messages are kept
  in the session, not in a cookie.
- A food that is used in logged meals cannot be deleted. Users cannot edit or delete own foods yet.
- The admin can edit a food in the same form as "+ Add Food Item" (/admin/foods/<id>/edit/).
  Only the name is required: empty numbers become 0 and an empty serving "1 serving".
- "View Profile" on the admin page shows the details of waiting and approved dietitians.
- The dietitian lists on the admin page show the specialty and experience above each name
  (optgroup), because the admin does not know the dietitians by name.
- "Download" in the admin reports makes a CSV file in Python (download_report).
- Reports are in tracker/admin_panel/reports.py. A regular user logged meals on at least half of
  the days of the week or month.
- Do not add a max attribute to number inputs that have no fixed width: the browser
  makes them narrower.
- Messages: the Message table and tracker/dietitian/chat.py. A client writes only to the assigned
  dietitian. After a new assignment, the new dietitian does not see the old messages.
- static/js/messages.js asks /messages/<id>/new/?after=<last id> every 5 seconds with
  fetch(), but not while the tab is hidden. No WebSockets. Sending is a normal POST form.
- The answer contains HTML made from the same templates/tracker/includes/ files as the
  page, so the design is in one place and the message text is escaped.
- The dietitian's "Review" pop-ups have an added "Send" button. A recommendation is a
  message with a category. Only a client can attach a file (PDF or picture, 5 MB), because
  the design has no attach button for the dietitian.
- SECRET_KEY is in .env (not in git). settings.py reads the file with plain Python.
  On a new computer, copy .env.example to .env and put a new key in it.
- My dietitian page: only the admin assigns dietitians. "Select dietitian" saves a request
  (Profile.requested_dietitian). The admin sees it under the dropdown, and saving the dropdown
  ends the request. "Message" in the directory explains the rule with an alert(). Dietitians have no photos, so client.svg
  is used. Languages and appointments have no data yet ("—" and "Not scheduled").
- Profile page: each section is its own form and view. A new email also becomes the
  username. A new weight is also saved as today's WeightEntry. The dietitian sees
  the dietary notes under "Dietary Restrictions".
- Reminder choices are saved, but no reminders are sent yet. Only metric units and the
  Asia/Dhaka time zone work. Choosing a profile photo saves it at once.
- Change password: /change-password/ uses Django's PasswordChangeForm for all roles.
  Users have the form on their profile page. Dietitians open the page with the name badge
  on their dashboard, and admins with the "Admin" box.
- Forgot password uses Django's built-in class-based views (the user allowed this
  exception). They are set up in tracker/urls.py. The reset email is printed in the
  terminal (EMAIL_BACKEND in settings.py). All password pages share base_password.html.
- Notifications: the Notification table and tracker/shared/notifications.py. The views call
  add_notification() for a message to a user and for a published meal plan, and
  check_calorie_limit() after saving a meal or a limit (once per day). No signals.
- The popover gets its data from a context processor (see settings.py). Opening it calls
  /notifications/read/ from static/js/user/notifications.js. Dietitians have no popover.
- Search: the boxes at the top open /search/?q=word (tracker/user_food/search.py), one page for all
  headings. Only on "My dietitian" does the box search the directory of that page.
- "Pages" in the search is a fixed list (PAGES in tracker/user_food/search.py). Change it when an article
  or a profile section changes.
- Favorites: FavoriteFood (user, food). "Save" / "Saved" in the meal logger uses fetch().
- Water entries have a "Delete" link that asks first.
- Dietitian application: "Apply for dietitian access" on the login page opens
  /register/?type=dietitian. After signing up, the dietitian fills in the details at
  /dietitian/apply/ and then waits. Without details (empty specialty), signing in and the
  status page lead to the details page, and the admin does not see the dietitian.
- Only the waiting dietitian of this session (applicant_id) can save the details. The
  status page sends visitors and rejected dietitians to the login page.
- The start date of a saved plan cannot be changed. For another week, choose the date on
  the plan builder before changing anything else, or open it with ?start=2026-12-25.
- The weight from profile step 1 is also today's WeightEntry.

## Commands (Windows PowerShell)
- Start the site: `venv\Scripts\python manage.py runserver`
- Run the tests: `venv\Scripts\python manage.py test --parallel 5`
- After changing models: `venv\Scripts\python manage.py makemigrations`, then
  `venv\Scripts\python manage.py migrate`
