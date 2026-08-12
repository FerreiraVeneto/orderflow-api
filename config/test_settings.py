"""Settings used only by the automated test suite."""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-not-a-secret")
os.environ.setdefault("POSTGRES_DB", "orderflow_test")
os.environ.setdefault("POSTGRES_USER", "orderflow_test")
os.environ.setdefault("POSTGRES_PASSWORD", "test-only-not-a-secret")

from config.settings import *  # noqa: E402, F403
