# Coral App - Django Project

## Setup Instructions

### Prerequisites
- Python 3.14+ installed

### Initial Setup

1. **Activate Virtual Environment**
   ```bash
   # On Windows
   .\venv\Scripts\activate
   
   # On macOS/Linux
   source venv/bin/activate
   ```

2. **Install Dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Create .env File**
   ```bash
   # Copy the example .env file and customize as needed
   copy .env.example .env
   ```

4. **Apply Migrations**
   ```bash
   python manage.py migrate
   ```

5. **Create Superuser (Admin Account)**
   ```bash
   python manage.py createsuperuser
   ```

### Local email verification and Google sign-in

- For the default email verification test, register with the email-and-password
  form and open the verification URL printed in the Django server terminal.
  Click **Verify email**, then sign in to reach **Pending Approval**.
- To receive that email in a test inbox, set `RESEND_API_KEY` and
  `DEFAULT_FROM_EMAIL` in the ignored project `.env`. Use a key with sending
  access and a sender on its verified domain, such as
  `CoralSense <verify@mail.coralsense.com.de>`. Open the link on the machine
  running Django because the link uses the local address.
- To enable Google sign-in, set `GOOGLE_OAUTH_CLIENT_ID` and
  `GOOGLE_OAUTH_CLIENT_SECRET` in `.env`. In Google Auth Platform, open the Web
  application client and add
  `http://127.0.0.1:8000/oauth/google/login/callback/` under **Authorized
  redirect URIs**. If you use `localhost` in the browser, also add
  `http://localhost:8000/oauth/google/login/callback/`. Use either `.env`
  credentials or a Google Social Application assigned to the Django site.
  New Google users receive a CoralSense verification email and then wait for
  administrator approval.

Restart the development server after editing `.env`.

### Running the Development Server

```bash
python manage.py runserver
```

The development server will start at `http://localhost:8000/`
Admin panel: `http://localhost:8000/admin/`

## Project Structure

```
coral_app/
├── coral_app/          # Project configuration
│   ├── settings.py     # Settings
│   ├── urls.py         # URL routing
│   ├── wsgi.py         # WSGI config
│   └── asgi.py         # ASGI config
├── manage.py           # Django management script
├── requirements.txt    # Python dependencies
├── venv/               # Virtual environment
├── .env.example        # Environment variables template
└── .gitignore          # Git ignore rules
```

## Creating Apps

To create a new Django app:

```bash
python manage.py startapp app_name
```

Then add the app to `INSTALLED_APPS` in `settings.py`.

## Useful Commands

- `python manage.py makemigrations` - Create migrations
- `python manage.py migrate` - Apply migrations
- `python manage.py createsuperuser` - Create admin user
- `python manage.py collectstatic` - Collect static files
- `python manage.py shell` - Django interactive shell
- `python manage.py test` - Run tests

## Next Steps

1. Configure your database in `settings.py` (currently using SQLite)
2. Create your first Django app
3. Define your models and views
4. Set up your URL routing

Happy coding! 🚀
