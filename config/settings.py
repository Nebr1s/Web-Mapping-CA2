"""Settings for the Dublin Spots LBS app. All secrets come from environment variables (.env)."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# os.environ["X"] (no default) = crash at start if missing, on purpose: never run with a made-up secret.
# The values are passed in by docker-compose.yml from .env (note the names differ: DJANGO_SECRET_KEY -> SECRET_KEY).
SECRET_KEY = os.environ["SECRET_KEY"]
DEBUG = os.environ.get("DEBUG", "False") == "True"  # env vars are strings, so compare to "True"
# Host names Django will answer to. Add the cloud domain here (via .env) when deploying, or every request is a 400.
ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.gis",  # GeoDjango: geometry fields + spatial lookups
    "rest_framework",
    "rest_framework_gis",  # GeoJSON serializers
    "places",
]

# Runs on every request/response, top to bottom on the way in. Order matters (sessions before auth, etc.).
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],  # project-level templates/ folder (index.html, login.html, sw.js)
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.contrib.gis.db.backends.postgis",
        "NAME": os.environ["DATABASE_NAME"],
        "USER": os.environ["DATABASE_USER"],
        "PASSWORD": os.environ["DATABASE_PASSWORD"],
        "HOST": os.environ["DATABASE_HOST"],  # "db" = the compose service name, resolved by Docker DNS
        "PORT": os.environ["DATABASE_PORT"],
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

LANGUAGE_CODE = "en-ie"
TIME_ZONE = "Europe/Dublin"
USE_I18N = True
USE_TZ = True

# Static files: source files live in static/. `collectstatic` copies them into STATIC_ROOT, a Docker volume
# shared with Nginx, which serves /static/ itself (Django never serves static files with DEBUG=False).
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/"

# Security headers / cookies (HTTPONLY = JavaScript cannot read the session cookie)
SESSION_COOKIE_HTTPONLY = True
# Nginx always sets X-Forwarded-Proto (overwriting any value from the client), so Django can trust it to know the
# browser used HTTPS. Needed for the CSRF origin check on the HTTPS cloud site (e.g. the login form).
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
# In the cloud (HTTPS=True from docker-compose.prod.yml) cookies are only ever sent over HTTPS
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = os.environ.get("HTTPS") == "True"
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

REST_FRAMEWORK = {
    # Session auth = the normal Django login cookie. It requires a CSRF token on writes (app.js sends X-CSRFToken).
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    # Anyone can read; only logged-in users can create/update/delete
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticatedOrReadOnly"],
}
