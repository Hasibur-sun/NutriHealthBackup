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
│   ├── forms.py            # Checks the data that people send
│   ├── views/              # One function for each page or action
│   │   ├── common.py       # Used by several views files
│   │   ├── account_views.py
│   │   ├── user_views.py
│   │   ├── dietitian_views.py
│   │   ├── admin_views.py
│   │   └── message_views.py
│   ├── helpers/            # Calculations and searches for the views
│   ├── tests/              # Automatic tests
│   └── migrations/         # Changes of the database tables, made by Django
├── templates/              # The HTML pages
│   ├── base*.html          # Shared headers and sidebars
│   └── tracker/
│       ├── accounts/  user/  dietitian/  admin/
│       └── includes/       # Small pieces used inside other pages
├── static/                 # CSS, JavaScript and images
└── docs/                   # The original design. Do not change it.
```

## The parts

Short names in the tables:

- **Views** are in `tracker/views/`, **helpers** in `tracker/helpers/` and **tests** in `tracker/tests/`.
- **Templates** are in `templates/tracker/`.
- **CSS** and **JavaScript** are in `static/`.
- **Forms** are classes in `tracker/forms.py`, and **tables** are classes in `tracker/models.py`.
- A star (*) means that another part uses it too.

### Accounts: register, login, dietitian application, profile setup and passwords

| What | Where |
| --- | --- |
| Views | `account_views.py` |
| Templates | `accounts/` |
| CSS | `css/login.css`, `css/register.css`, `css/profile.css`, `dietitian/CSS/status.css`, `dietitian/CSS/team-theme.css`* |
| JavaScript | A few lines inside `base_profile.html` |
| Helpers | None |
| Forms | `RegisterForm`, `DietitianRegisterForm`, `LoginForm`, `DietitianApplicationForm`, `ProfileStep1Form`, `ProfileStep2Form`, `ProfileStep3Form` |
| Tables | `User`*, `Profile`*, `DietitianProfile`* |
| Tests | `test_accounts.py` |

Django's own views handle "Forgot password". They are set up in `tracker/urls.py`.

### User: overview, meals, habits, plans, recipes, search and profile

| What | Where |
| --- | --- |
| Views | `user_views.py` |
| Templates | `user/` (`client_messages.html` belongs to Messages) |
| CSS | `css/dashboard.css` (all user pages), `css/meals.css`, `css/habits.css`, `css/meal-plans.css`, `css/recipes-guides.css`, `css/dietitian.css` (the "My dietitian" page), `css/user-profile.css` |
| JavaScript | `js/overview.js`, `js/meals.js`, `js/notifications.js`, and a few lines inside `my_dietitian.html` |
| Helpers | `nutrition.py`*, `habits.py`, `meal_plans.py`*, `search.py`, `notifications.py`* |
| Forms | `MealForm`, `WaterForm`, `SleepForm`, `SleepGoalForm`, `WeightForm`, `PersonalDetailsForm`, `HealthProfileForm`, `PreferencesForm` |
| Tables | `Meal`*, `MealItem`*, `FavoriteFood`, `WaterEntry`, `SleepEntry`, `WeightEntry`*, `Notification`* |
| Tests | `test_user.py` |

### Dietitian: dashboard, clients, meal plans and resources

| What | Where |
| --- | --- |
| Views | `dietitian_views.py` |
| Templates | `dietitian/` (`messages.html` belongs to Messages) |
| CSS | `dietitian/CSS/dietitan.css` (dashboard), `dietitian/CSS/client-pages.css`, `dietitian/CSS/meal-plans.css`, `dietitian/CSS/services.css`*, `dietitian/CSS/sidebar.css`*, `dietitian/CSS/team-theme.css`* |
| JavaScript | A few lines inside `client_details.html`, `plan_builder.html` and `resources.html` |
| Helpers | `clients.py`*, `meal_plans.py`*, `nutrition.py`*, `chat.py`*, `notifications.py`* |
| Forms | `CalorieLimitForm`, `MealPlanForm`, `RecipeForm` |
| Tables | `CalorieLimit`*, `MealPlan`*, `MealPlanItem`*, `Recipe`* |
| Tests | `test_dietitian.py` |

### Admin: users, dietitian approval, foods and reports

| What | Where |
| --- | --- |
| Views | `admin_views.py` |
| Templates | `admin/` |
| CSS | `css/admin.css` |
| JavaScript | None, only a small `onchange` in the page |
| Helpers | `reports.py` |
| Forms | `AddUserForm`, `AssignDietitianForm`, `FoodForm` |
| Tables | `Food`*, `User`*, `Profile`*, `DietitianProfile`* |
| Tests | `test_admin.py` |

### Messages: the chat between a client and their dietitian

| What | Where |
| --- | --- |
| Views | `message_views.py` |
| Templates | `user/client_messages.html`, `dietitian/messages.html`, and the four message files in `includes/` |
| CSS | `css/messages.css` (client), `dietitian/CSS/services.css`* (dietitian) |
| JavaScript | `js/messages.js` |
| Helpers | `chat.py`*, `clients.py`*, `notifications.py`* |
| Forms | `MessageForm` |
| Tables | `Message` |
| Tests | `test_messages.py` |

## Shared files: ask the team first

A change in these files can break the part of a teammate.

| File | Why it is shared |
| --- | --- |
| `tracker/views/common.py` | Role checks and small functions for several views files |
| `tracker/tests/base.py` | The setup of all tests |
| `tracker/models.py` | All database tables. A change also needs a new migration. |
| `tracker/forms.py` | All forms |
| `tracker/urls.py` | All addresses |
| `templates/base.html`, `base_user.html`, `base_dietitian.html`, `base_profile.html`, `base_password.html` | Headers and sidebars of many pages |
| `templates/tracker/includes/` | Small pieces used by several pages |
| `static/css/styles.css` | The CSS of nearly every page |
| Everything with a star (*) in the tables above | More than one part uses it |

`nutrihealth/settings.py` is shared too.

If two people change models at the same time, both get a migration with the same number. So only one person at a time should run `makemigrations`.

## The path of one request

Example: a user adds 250 ml of water on the "Daily habits" page.

```text
urls.py  ->  view  ->  form  ->  model  ->  template
```

1. **urls.py:** the browser sends the form to `/habits/water/`. This address belongs to `add_water`.
2. **View:** `add_water` in `user_views.py` checks that the person is logged in as a user.
3. **Form:** `WaterForm` checks the amount. It must be between 1 and 5000 ml.
4. **Model:** the view saves a new `WaterEntry` row in the database.
5. **Template:** the view sends the browser back to `/habits/`. There, the `habits` view reads the new total and shows it with `user/habits.html`.

## Before you share your work

1. Work on your own branch: `git switch -c my-change`
2. Run all tests: `venv\Scripts\python manage.py test`
3. If you changed `models.py`, also add the new migration file to your commit.
