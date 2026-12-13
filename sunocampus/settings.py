"""
Django settings for the SunoCampus project.

SunoCampus - College Complaint & Service Request Management System.

This file is the single control centre of the whole application: it tells Django
which apps exist, which database to talk to, where templates and static files
live, and how authentication behaves.
"""

from pathlib import Path
import os

from dotenv import load_dotenv

# BASE_DIR points at the folder that contains manage.py.
# Every other path in this file is built relative to it, so the project can be
# copied to any machine without editing absolute paths.
BASE_DIR = Path(__file__).resolve().parent.parent

# Load key=value pairs from the .env file into environment variables.
load_dotenv(BASE_DIR / ".env")


def env(key, default=""):
    """Small helper: read an environment variable with a fallback."""
    return os.environ.get(key, default)


# ---------------------------------------------------------------------------
# Core security settings
# ---------------------------------------------------------------------------
SECRET_KEY = env(
    "SECRET_KEY",
    "django-insecure-dev-key-change-me-before-any-real-deployment",
)

# DEBUG must be False in production. It is read from .env so we never have to
# edit code when moving between development and deployment.
DEBUG = env("DEBUG", "True").lower() == "true"

ALLOWED_HOSTS = [h.strip() for h in env("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]


# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    # Django's own apps
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",

    # SunoCampus apps
    "accounts",       # users, roles, departments, profiles, authentication
    "complaints",     # complaints, categories, status history, feedback
    "dashboard",      # role-based dashboards, statistics, notifications
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",          # CSRF protection
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "sunocampus.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # Project-wide templates live in /templates, app templates in app/templates.
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                # Custom: makes unread-notification count available in every template.
                "dashboard.context_processors.notification_context",
            ],
        },
    },
]

WSGI_APPLICATION = "sunocampus.wsgi.application"


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
# SunoCampus is designed for MySQL. Set DB_ENGINE=mysql in .env (plus the
# credentials below) to use it. If DB_ENGINE is anything else, Django falls back
# to SQLite so the project still runs on a machine without a MySQL server.
if env("DB_ENGINE", "sqlite").lower() == "mysql":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": env("DB_NAME", "sunocampus_db"),
            "USER": env("DB_USER", "root"),
            "PASSWORD": env("DB_PASSWORD", ""),
            "HOST": env("DB_HOST", "127.0.0.1"),
            "PORT": env("DB_PORT", "3306"),
            "OPTIONS": {
                "charset": "utf8mb4",
                # STRICT_TRANS_TABLES makes MySQL reject invalid data instead of
                # silently truncating it - important for data integrity.
                "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
            },
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
# We replace Django's default User with our own so that every user carries a
# 'role' field (STUDENT / STAFF / ADMIN). This must be set before the first
# migration is ever run.
AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Where @login_required sends anonymous users, and where to go after login/logout.
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "dashboard:home"
LOGOUT_REDIRECT_URL = "accounts:login"

# Session security
SESSION_COOKIE_HTTPONLY = True      # JavaScript cannot read the session cookie
SESSION_COOKIE_AGE = 60 * 60 * 8    # 8 hours
SESSION_EXPIRE_AT_BROWSER_CLOSE = False
CSRF_COOKIE_HTTPONLY = False        # JS must read the CSRF token for AJAX POSTs
X_FRAME_OPTIONS = "DENY"            # clickjacking protection

if not DEBUG:
    # Only meaningful once the site is served over HTTPS.
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_BROWSER_XSS_FILTER = True
    SECURE_CONTENT_TYPE_NOSNIFF = True


# ---------------------------------------------------------------------------
# Internationalisation
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True


# ---------------------------------------------------------------------------
# Static and media files
# ---------------------------------------------------------------------------
# STATIC = files we write (CSS, JS, images used by the design).
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"   # target of `collectstatic` for deployment

# MEDIA = files users upload (complaint photographs).
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Bootstrap-friendly names for Django's message framework.
from django.contrib.messages import constants as message_constants  # noqa: E402

MESSAGE_TAGS = {
    message_constants.DEBUG: "secondary",
    message_constants.INFO: "info",
    message_constants.SUCCESS: "success",
    message_constants.WARNING: "warning",
    message_constants.ERROR: "danger",
}

# Maximum size (bytes) allowed for a complaint photograph - 5 MB.
MAX_UPLOAD_SIZE = 5 * 1024 * 1024
