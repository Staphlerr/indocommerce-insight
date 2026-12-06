"""Django settings with opt-in CockroachDB connectivity."""

import os
from django.core.exceptions import ImproperlyConfigured

from .database import cockroach_database_config
from .environment import BASE_DIR, load_local_env


load_local_env(BASE_DIR / ".env")
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "local-development-only-change-me")
DEBUG = os.getenv("DJANGO_DEBUG", "true").lower() in {"1", "true", "yes"}
ALLOWED_HOSTS = [host.strip() for host in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",") if host.strip()]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "dashboard",
    "analytics",
    "transactions",
    "cockroach_lab",
]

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
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.debug",
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
COCKROACH_DATABASE_URL = os.getenv("COCKROACH_DATABASE_URL", "").strip()
if COCKROACH_DATABASE_URL:
    try:
        DATABASES["default"] = cockroach_database_config(
            COCKROACH_DATABASE_URL,
            allow_insecure_local=os.getenv("COCKROACH_ALLOW_INSECURE_LOCAL", "false").lower() in {"1", "true", "yes"},
        )
    except ValueError as exc:
        raise ImproperlyConfigured(str(exc)) from None
DISABLE_COCKROACHDB_TELEMETRY = True
AUTH_PASSWORD_VALIDATORS = []
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Jakarta"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
COCKROACH_LAB_RUNNER_ENABLED = os.getenv("COCKROACH_LAB_RUNNER_ENABLED", "true").lower() in {"1", "true", "yes"}
