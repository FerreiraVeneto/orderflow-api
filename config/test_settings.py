"""Settings used only by the automated test suite."""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-not-a-secret")
os.environ.setdefault("POSTGRES_DB", "orderflow_test")
os.environ.setdefault("POSTGRES_USER", "orderflow_test")
os.environ.setdefault("POSTGRES_PASSWORD", "test-only-not-a-secret")

from config.settings import *  # noqa: E402, F403

# Portable unit and API tests use an isolated in-memory database. The normal
# application settings remain PostgreSQL-only; PostgreSQL-specific integration
# tests will require a real PostgreSQL service.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}
