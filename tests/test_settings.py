from django.conf import settings


def test_test_settings_use_an_explicit_non_secret_key() -> None:
    assert settings.SECRET_KEY == "test-only-not-a-secret"


def test_database_backend_is_postgresql() -> None:
    assert settings.DATABASES["default"]["ENGINE"] == "django.db.backends.postgresql"
