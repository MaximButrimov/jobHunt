import pytest
from pydantic import ValidationError

from app.config import Settings, get_settings
from tests.support import TEST_DATABASE_URL, make_settings


def test_database_url_is_required() -> None:
    with pytest.raises(ValidationError, match="database_url"):
        get_settings()


def test_reads_prefixed_environment_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JSA_DATABASE_URL", TEST_DATABASE_URL)
    monkeypatch.setenv("JSA_API_PORT", "8123")

    settings = get_settings()

    assert settings.database_url.get_secret_value() == TEST_DATABASE_URL
    assert settings.api_port == 8123


def test_database_url_is_not_revealed_in_repr() -> None:
    settings = make_settings()

    assert "synthetic-password" not in repr(settings)


def test_rejects_non_async_postgres_database_url() -> None:
    with pytest.raises(ValidationError, match="postgresql\\+asyncpg://"):
        make_settings(database_url="sqlite:///local.db")


@pytest.mark.parametrize("host", ["127.0.0.1", "127.0.0.2", "::1", "localhost"])
def test_accepts_loopback_bind_addresses(host: str) -> None:
    assert make_settings(api_host=host).api_host == host


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.1.20", "example.test"])  # noqa: S104
def test_rejects_non_loopback_bind_addresses(host: str) -> None:
    with pytest.raises(ValidationError, match="loopback"):
        make_settings(api_host=host)


@pytest.mark.parametrize("field", ["allowed_hosts", "cors_allowed_origins"])
def test_rejects_wildcard_hosts_and_origins(field: str) -> None:
    with pytest.raises(ValidationError, match="wildcards"):
        make_settings(**{field: ["*"]})


def test_settings_are_immutable() -> None:
    settings = make_settings()

    with pytest.raises(ValidationError):
        settings.api_port = 9000  # type: ignore[misc]


def test_defaults_are_local_only() -> None:
    settings = make_settings()

    assert settings.api_host == "127.0.0.1"
    assert set(settings.allowed_hosts) == {"127.0.0.1", "localhost"}
    assert isinstance(settings, Settings)
