"""Database URL handling: Neon-style strings, special characters in passwords, and never leaking the password."""
from __future__ import annotations

from urllib.parse import quote, urlsplit

import pytest

import settings

NEON = "postgresql://app_user:s3cret@ep-cool-name-123456-pooler.eu-central-1.aws.neon.tech/neondb"


def test_postgres_scheme_is_rewritten():
    assert settings.normalise_database_url("postgres://u:p@host.example.com/db").startswith("postgresql://")


def test_neon_hosts_get_sslmode_when_missing():
    assert "sslmode=require" in settings.normalise_database_url(NEON)


def test_existing_sslmode_and_other_options_are_kept():
    url = settings.normalise_database_url(NEON + "?sslmode=verify-full&channel_binding=require")
    assert "sslmode=verify-full" in url and "channel_binding=require" in url
    assert "sslmode=require" not in url


def test_non_neon_hosts_are_left_alone():
    assert "sslmode" not in settings.normalise_database_url("postgresql://u:p@db.internal:5432/app")


@pytest.mark.parametrize("bad", ["mysql://u:p@h/db", "http://example.com", "not a url", "postgresql:///db"])
def test_bad_urls_are_refused_with_a_clear_message(bad):
    with pytest.raises(SystemExit) as e:
        settings.normalise_database_url(bad)
    assert "DATABASE_URL" in str(e.value)


def test_password_with_special_characters_survives():
    password = "p@ss/w:rd#1%"
    url = f"postgresql://user:{quote(password, safe='')}@ep-x.neon.tech/db"
    out = settings.normalise_database_url(url)
    assert urlsplit(out).netloc == urlsplit(url).netloc


def test_redaction_never_contains_the_password():
    out = settings.redact_database_url(NEON + "?sslmode=require")
    assert "s3cret" not in out and "app_user:***@" in out and out.endswith("/neondb")


def test_database_url_prefers_the_explicit_setting(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", NEON)
    monkeypatch.setenv("POSTGRES_PASSWORD", "ignored")
    assert "neon.tech" in settings.database_url() and "ignored" not in settings.database_url()


def test_local_url_is_built_with_an_encoded_password(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("POSTGRES_USER", "me")
    monkeypatch.setenv("POSTGRES_PASSWORD", "a b/c@d")
    monkeypatch.setenv("POSTGRES_DB", "app")
    monkeypatch.setenv("POSTGRES_PORT", "5544")
    p = urlsplit(settings.database_url())
    assert (p.username, p.hostname, p.port, p.path) == ("me", "127.0.0.1", 5544, "/app")
    assert "a%20b%2Fc%40d" in settings.database_url()


def test_local_url_without_a_password_fails_loudly(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)
    with pytest.raises(SystemExit):
        settings.database_url()
