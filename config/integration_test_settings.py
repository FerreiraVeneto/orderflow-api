"""Settings for integration tests that require a real PostgreSQL database."""

import os

from django.core.exceptions import ImproperlyConfigured

from config.settings import *  # noqa: F403

test_database_name = os.getenv("POSTGRES_TEST_DB", "test_orderflow")
if not test_database_name.startswith("test_"):
    message = "POSTGRES_TEST_DB must start with 'test_'."
    raise ImproperlyConfigured(message)
if test_database_name == DATABASES["default"]["NAME"]:  # noqa: F405
    message = "The integration test database must differ from POSTGRES_DB."
    raise ImproperlyConfigured(message)

# Each concurrency worker explicitly opens and closes its own connection. A
# persistent connection keeps the same PostgreSQL backend throughout APIClient's
# request-start signal, making lock observation deterministic.
DATABASES["default"]["CONN_MAX_AGE"] = None  # noqa: F405
DATABASES["default"]["OPTIONS"] = {  # noqa: F405
    "options": "-c lock_timeout=5s -c statement_timeout=10s",
}
DATABASES["default"]["TEST"] = {  # noqa: F405
    "NAME": test_database_name,
}
