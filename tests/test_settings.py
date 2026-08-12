from django.conf import settings

from config import settings as normal_settings


def test_test_settings_use_an_explicit_non_secret_key() -> None:
    assert settings.SECRET_KEY == "test-only-not-a-secret"


def test_normal_database_backend_is_postgresql() -> None:
    assert (
        normal_settings.DATABASES["default"]["ENGINE"]
        == "django.db.backends.postgresql"
    )


def test_portable_test_database_backend_is_sqlite() -> None:
    assert settings.DATABASES["default"]["ENGINE"] == "django.db.backends.sqlite3"
