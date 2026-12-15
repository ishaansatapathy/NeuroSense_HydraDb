"""
Most API tests were written before login existed and exercise data handling, not access control, so they run
with AUTH_MODE=off. Tests marked @pytest.mark.auth run with login enforced, exactly as a real server does, and tests
marked @pytest.mark.consent with the consent requirement on (it is on by default in the server).
"""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("RAG_WARMUP", "0")  # tests must not load the embedding model when an app starts


@pytest.fixture(autouse=True)
def _no_openai_network(monkeypatch):
    """Tests never call OpenAI, even with a real key in .env: constructing a client fails loudly."""
    try:
        import openai
    except ImportError:
        return

    def blocked(*_a, **_k):
        raise RuntimeError("OpenAI network access is disabled in tests")

    monkeypatch.setattr(openai, "OpenAI", blocked)


@pytest.fixture(autouse=True)
def _auth_mode(request, monkeypatch):
    import auth
    import server

    auth.cache.clear()
    auth.forget_access()
    for limiter in (server.LOGIN_LIMIT, server.LOGIN_IP_LIMIT, server.SIGNUP_LIMIT):
        limiter.reset()
    if request.node.get_closest_marker("auth") is None:
        monkeypatch.setattr(server, "AUTH_MODE", "off")
    # Consent is tested on its own (@pytest.mark.consent); the older suites exercise data handling, not consent.
    if request.node.get_closest_marker("consent") is None:
        monkeypatch.setattr(server, "REQUIRE_CONSENT", False)
    yield
    auth.cache.clear()
    auth.forget_access()
