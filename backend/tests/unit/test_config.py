"""Tests for app.core.config — environment validation and production safety."""

import pytest
from pydantic import ValidationError

from app.core.config import Environment, Settings
from tests.helpers import make_settings

STRONG_SECRET = "k" * 48
PROD_DB_URL = "postgresql+psycopg://shopwise:s3cure-Pa55word@db.internal:5432/shopwise"


def prod_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "app_env": "production",
        "debug": False,
        "database_url": PROD_DB_URL,
        "jwt_secret_key": STRONG_SECRET,
        "cors_allowed_origins": "https://shopwise.example",
        "refresh_cookie_secure": True,
    }
    values.update(overrides)
    return make_settings(**values)


def test_safe_defaults() -> None:
    settings = make_settings(app_env="development")
    assert settings.debug is False
    assert settings.app_env is Environment.DEVELOPMENT
    assert settings.log_level == "INFO"
    assert settings.cors_allowed_origins == ["http://localhost:3000"]
    assert not settings.is_production


def test_database_url_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)  # CI sets it globally
    with pytest.raises(ValidationError, match="database_url"):
        Settings(_env_file=None)


def test_database_url_must_use_psycopg_driver() -> None:
    with pytest.raises(ValidationError, match="PostgreSQL with the psycopg driver"):
        make_settings(database_url="sqlite:///shopwise.db")


@pytest.mark.parametrize(
    ("input_url", "expected_url"),
    [
        ("postgresql://user:secret@host/db", "postgresql+psycopg://user:secret@host/db"),
        ("postgres://user:secret@host/db", "postgresql+psycopg://user:secret@host/db"),
    ],
)
def test_standard_managed_postgres_urls_use_psycopg(input_url: str, expected_url: str) -> None:
    settings = make_settings(database_url=input_url)
    assert settings.database_url.get_secret_value() == expected_url


def test_database_url_is_secret_in_repr() -> None:
    settings = make_settings(database_url="postgresql+psycopg://u:hunter2@h/db")
    assert "hunter2" not in repr(settings)
    assert "hunter2" not in str(settings.model_dump())


def test_cors_origins_are_split_from_comma_separated_string() -> None:
    settings = make_settings(cors_allowed_origins=" http://a.test , http://b.test ,")
    assert settings.cors_allowed_origins == ["http://a.test", "http://b.test"]


def test_cors_wildcard_is_rejected() -> None:
    with pytest.raises(ValidationError, match="explicit origins"):
        make_settings(cors_allowed_origins="*")


def test_log_level_is_normalized_and_validated() -> None:
    assert make_settings(log_level="debug").log_level == "DEBUG"
    with pytest.raises(ValidationError, match="unsupported log level"):
        make_settings(log_level="verbose")


def test_settings_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://env:pw@envhost/envdb")
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "http://x.test,http://y.test")
    settings = Settings(_env_file=None)
    assert settings.database_url.get_secret_value().endswith("@envhost/envdb")
    assert settings.cors_allowed_origins == ["http://x.test", "http://y.test"]


# ------------------------------------------------------------------ production safety
def test_valid_production_configuration_is_accepted() -> None:
    settings = prod_settings()
    assert settings.is_production


def test_production_rejects_debug() -> None:
    with pytest.raises(ValidationError, match="DEBUG must be false"):
        prod_settings(debug=True)


@pytest.mark.parametrize(
    "secret",
    [
        "replace-with-a-long-random-secret",  # value from .env.example
        "dev-only-insecure-jwt-secret-change-me",  # built-in default
        "x" * 40 + "CHANGE-ME",
        "too-short-but-real",
    ],
)
def test_production_rejects_placeholder_or_short_jwt_secret(secret: str) -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY") as info:
        prod_settings(jwt_secret_key=secret)
    assert secret not in str(info.value)  # never echo the secret back


def test_configuration_errors_never_echo_any_part_of_the_input() -> None:
    # Found in Sprint 8: Pydantic's default error text includes a truncated copy of
    # the input (e.g. "...h-a-long-random-secret"), which leaked into start-up logs.
    secret = "replace-with-a-long-random-secret-tail-QWERTY"
    password = "change-me-ZXCVBN-password"
    with pytest.raises(ValidationError) as info:
        prod_settings(
            jwt_secret_key=secret,
            database_url=f"postgresql+psycopg://u:{password}@h/db",
            refresh_cookie_secure=False,
        )
    text = str(info.value)
    assert "input_value" not in text
    for fragment in ("QWERTY", "ZXCVBN", "tail", "random-secret"):
        assert fragment not in text
    # Each problem is still named, so the operator knows what to fix.
    assert "JWT_SECRET_KEY" in text and "DATABASE_URL" in text


def test_production_rejects_default_jwt_secret_when_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    values = {
        "app_env": "production",
        "database_url": PROD_DB_URL,
        "cors_allowed_origins": "https://shopwise.example",
    }
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(_env_file=None, **values)


def test_production_rejects_placeholder_database_password() -> None:
    with pytest.raises(ValidationError, match="DATABASE_URL contains a placeholder"):
        prod_settings(database_url="postgresql+psycopg://u:change-me-local-only@h/db")


def test_production_requires_https_origins() -> None:
    with pytest.raises(ValidationError, match="https://"):
        prod_settings(cors_allowed_origins="http://shopwise.example")


def test_production_requires_secure_refresh_cookie() -> None:
    with pytest.raises(ValidationError, match="REFRESH_COOKIE_SECURE"):
        prod_settings(refresh_cookie_secure=False)


def test_auth_defaults_match_the_security_architecture() -> None:
    settings = make_settings()
    assert settings.jwt_algorithm == "HS256"
    assert settings.access_token_ttl_minutes == 15
    assert settings.refresh_token_ttl_days == 7
    assert settings.rate_limit_auth_per_minute == 10


def test_trusted_proxies_default_to_none_and_parse_from_csv() -> None:
    assert make_settings().trusted_proxy_ips == []
    settings = make_settings(trusted_proxy_ips=" 10.0.0.5 , 10.1.0.0/16,::1 ")
    assert settings.trusted_proxy_ips == ["10.0.0.5", "10.1.0.0/16", "::1"]


@pytest.mark.parametrize("value", ["localhost", "10.0.0.300", "0.0.0.0/0", "::/0"])
def test_invalid_or_catch_all_trusted_proxies_are_rejected(value: str) -> None:
    with pytest.raises(ValidationError, match="TRUSTED_PROXY_IPS"):
        make_settings(trusted_proxy_ips=value)


def test_general_rate_limit_defaults_to_120_per_minute() -> None:
    assert make_settings().rate_limit_default_per_minute == 120


def test_only_hs256_is_accepted_as_jwt_algorithm() -> None:
    # "none" or an asymmetric algorithm would enable algorithm-confusion attacks.
    for algorithm in ("none", "RS256", "HS512"):
        with pytest.raises(ValidationError, match="jwt_algorithm"):
            make_settings(jwt_algorithm=algorithm)


def test_production_reports_all_problems_at_once() -> None:
    with pytest.raises(ValidationError) as info:
        prod_settings(debug=True, jwt_secret_key="short")
    message = str(info.value)
    assert "DEBUG" in message
    assert "JWT_SECRET_KEY" in message


def test_non_production_tolerates_development_values() -> None:
    settings = make_settings(app_env="development", debug=True)
    assert settings.debug is True
