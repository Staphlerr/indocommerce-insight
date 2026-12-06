"""Isolated tests: never connect to the team's CockroachDB cluster."""

import os

# Set these before importing settings so .env cannot activate the live backend.
os.environ["COCKROACH_DATABASE_URL"] = ""
os.environ["COCKROACH_ALLOW_INSECURE_LOCAL"] = "false"

from .settings import *  # noqa: E402,F403

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
COCKROACH_LAB_RUNNER_ENABLED = False
