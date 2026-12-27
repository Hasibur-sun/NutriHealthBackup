# Team guide

This guide shows where each part of NutriHealth is, so everybody can find their own files.
To set up the project, read [README.md](README.md).

## Folder tree

```text
NutriHealth/
├── manage.py               # Runs the Django commands
├── nutrihealth/            # Settings of the project
├── tracker/                # The Django app: all Python code
│   ├── urls.py             # The address of every page
│   ├── models.py           # The database tables
│   ├── user_food/          # User 1
│   ├── user_health/        # User 2
│   ├── dietitian/          # Dietitian
│   ├── admin_panel/        # Admin
│   ├── shared/             # Code that several teammates use. Ask before changing it
│   ├── management/         # The command add_demo_data, which adds made-up people
│   └── migrations/         # Changes of the database tables, made by Django
├── templates/              # The HTML pages
│   ├── base*.html          # Shared headers and sidebars
│   └── tracker/
│       ├── accounts/  user/  dietitian/  admin/
│       └── includes/       # Small pieces used inside other pages
├── static/
│   ├── css/                # styles.css (all pages), accounts/  user/  admin/
│   ├── js/                 # messages.js, user/
│   ├── dietitian/          # CSS and images of the dietitian pages
│   └── images/             # Images of the other pages
└── docs/                   # The original design, for the GitHub Pages demo. Do not change it.
```

## Who does what

Every teammate has one folder for the Python code:

| Teammate | Python folder | Pages |
| --- | --- | --- |
| **User 1** | `tracker/user_food/` | Overview, meals, meal plans, recipes, search |
| **User 2** | `tracker/user_health/` | Habits, my dietitian, profile, notifications |
| **Dietitian** | `tracker/dietitian/` | Dietitian pages, and the messages of both sides |
| **Admin** | `tracker/admin_panel/` | Admin page, and the accounts (register, login, passwords) |

Messages and accounts belong to more than one role, so each has one teammate here. The team
can change this.

Each folder has the same kinds of files:

- **`..._views.py`:** one function for each page or action
- **`..._forms.py`:** checks the data that people send
- **`test_....py`:** automatic tests
- **Helpers:** calculations and searches for the views, such as `habits.py`

The HTML and CSS files are not in these folders. In the tables below:

- Helpers without a folder name are in the folder of that teammate.
- **Templates** are in `templates/tracker/`.
- **CSS** and **JavaScript** are in `static/`.
- **Tables** are classes in `tracker/models.py`.
- A star (*) means that another teammate uses it too.

### User 1: food pages

Python folder: `tracker/user_food/`

| What | Where |
| --- | --- |
| Views | `user_food_views.py` |
| Forms | `user_food_forms.py` |
| Templates | `user/overview.html`, `user/meals.html`, `user/meal_plans.html`, `user/recipes_guides.html`, `user/search.html` |
| CSS | `css/user/dashboard.css`* (all user pages), `css/user/meals.css`, `css/user/meal-plans.css`, `css/user/recipes-guides.css` |
| JavaScript | `js/user/overview.js`, `js/user/meals.js` |
| Helpers | `shared/nutrition.py`*, `shared/meal_plans.py`*, `search.py` |
| Tables | `Meal`*, `MealItem`*, `FavoriteFood` |
| Tests | `test_user_food.py` |

### User 2: health pages

Python folder: `tracker/user_health/`

| What | Where |
| --- | --- |
| Views | `user_health_views.py` |
| Forms | `user_health_forms.py`* |
| Templates | `user/habits.html`, `user/my_dietitian.html`, `user/user_profile.html` |
| CSS | `css/user/habits.css`, `css/user/dietitian.css` (the "My dietitian" page), `css/user/user-profile.css` |
| JavaScript | `js/user/notifications.js`, and a few lines inside `my_dietitian.html` |
| Helpers | `habits.py`*, `shared/notifications.py`* |
| Tables | `WaterEntry`*, `SleepEntry`*, `WeightEntry`*, `Notification`* |
| Tests | `test_user_health.py` |

### Dietitian: dashboard, clients, meal plans, resources and messages

Python folder: `tracker/dietitian/`

| What | Where |
| --- | --- |
| Views | `dietitian_views.py`, `message_views.py` |
| Forms | `dietitian_forms.py`, `message_forms.py` |
| Templates | `dietitian/`, `user/client_messages.html`, and the four message files in `includes/` |
| CSS | `dietitian/CSS/` (`status.css` belongs to the accounts), `css/user/messages.css` (the messages of a client) |
| JavaScript | `js/messages.js`, and a few lines inside `client_details.html`, `plan_builder.html` and `resources.html` |
| Helpers | `clients.py`, `chat.py`*, `shared/meal_plans.py`*, `shared/nutrition.py`*, `shared/notifications.py`* |
| Tables | `CalorieLimit`*, `MealPlan`*, `MealPlanItem`*, `Recipe`*, `Guide`*, `Message`* |
| Tests | `test_dietitian.py`, `test_messages.py` |

### Admin: admin page and accounts

Python folder: `tracker/admin_panel/`

| What | Where |
| --- | --- |
| Views | `admin_views.py`, `account_views.py` |
| Forms | `admin_forms.py`, `account_forms.py` |
| Templates | `admin/` (`admin_dashboard.html`, and `dietitian_profile.html` for "View Profile"), `accounts/` |
| CSS | `css/admin/admin.css`, `css/accounts/`, `dietitian/CSS/status.css` |
| JavaScript | A few lines inside `base_profile.html`, and a small `onchange` in the admin page |
| Helpers | `reports.py` |
| Tables | `User`*, `Profile`*, `DietitianProfile`*, `Food`*, `ContactMessage` |
| Tests | `test_admin.py`, `test_accounts.py` |

Django's own views handle "Forgot password". They are set up in `tracker/urls.py`.

## Shared files: ask the team first

A change in these files can break the part of a teammate.

| File | Why it is shared |
| --- | --- |
| `tracker/shared/common.py` | Role checks and small functions for several views files |
| `tracker/shared/base.py` | The setup of all tests |
| `tracker/shared/nutrition.py`, `meal_plans.py`, `notifications.py` | Calculations for the pages of several teammates |
| `tracker/models.py` | All database tables. A change also needs a new migration. Only one person at a time should run `makemigrations`, or two migrations get the same number. |
| `tracker/shared/common_forms.py` | Checks that several forms files use |
| `tracker/urls.py` | All addresses |
| `templates/base.html`, `base_user.html`, `base_dietitian.html`, `base_profile.html`, `base_password.html` | Headers and sidebars of many pages |
| `templates/tracker/includes/` | Small pieces used by several pages |
| `static/css/styles.css` | The CSS of nearly every page |
| Everything with a star (*) in the tables above | More than one part uses it |

`nutrihealth/settings.py` is shared too.

## Uploaded files

Uploaded files are saved in `media/`, which is not in git. The database saves only the path.

| Folder | What | Who can open it |
| --- | --- | --- |
| `media/recipes/` | Recipe photos | Everybody |
| `media/guides/` | PDF guides | Everybody who is logged in |
| `media/photos/` | Profile photos | The user and the assigned dietitian |
| `media/messages/` | Files in messages | The two people of the conversation |

Only the recipe photos have a public address. The others open through a view that checks who
is asking: `guide_file`, `profile_photo` and `message_file`.

## Demo people

`venv\Scripts\python manage.py add_demo_data` adds made-up users and dietitians with 14 days
of data to your own database. The emails and the password are at the top of
`tracker/management/commands/add_demo_data.py`. Use them only on your own computer.

## The path of one request

Example: a user adds 250 ml of water on the "Daily habits" page.

```text
urls.py  ->  view  ->  form  ->  model  ->  template
```

1. **urls.py:** the browser sends the form to `/habits/water/`. This address belongs to `add_water`.
2. **View:** `add_water` in `user_health_views.py` checks that the person is logged in as a user.
3. **Form:** `WaterForm` checks the amount. It must be between 1 and 5000 ml.
4. **Model:** the view saves a new `WaterEntry` row in the database.
5. **Template:** the view sends the browser back to `/habits/`. There, the `habits` view reads the new total and shows it with `user/habits.html`.

## Before you share your work

1. Work on your own branch: `git switch -c my-change`
2. Run all tests: `venv\Scripts\python manage.py test`
3. If you changed `models.py`, also add the new migration file to your commit.
