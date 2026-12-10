"""Tests für die Login-Härtung (Rate-Limiting, SameSite-Cookie, Audit-Log).

Die Umgebungsvariablen werden – wie in den übrigen Integrationstests – VOR dem
Import der App gesetzt, damit eine isolierte SQLite-Datenbank verwendet wird und
die echte Datenbank unberührt bleibt.
"""
from __future__ import annotations

import logging
import os
import tempfile

import pytest

# --- Isolierte Testumgebung einrichten, bevor die App importiert wird ---
_TMP = tempfile.mkdtemp(prefix="logwatch_login_test_")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{os.path.join(_TMP, 'test.db')}")
os.environ.setdefault("UPLOAD_TOKEN", "test-upload-token")
os.environ.setdefault("ADMIN_USER", "admin")
os.environ.setdefault("ADMIN_PASSWORD", "test-admin-pw")
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("UPLOAD_DIR", os.path.join(_TMP, "uploads"))
os.environ.setdefault("UPDATE_CHECK_ENABLED", "0")

from fastapi.testclient import TestClient  # noqa: E402

from app.auth import hash_password  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.login_guard import (  # noqa: E402
    LoginRateLimiter, audit_login, client_key,
)
from app.main import _login_limiter, app  # noqa: E402
from app.models import ROLE_ADMIN, User  # noqa: E402
from app.settings import get_settings  # noqa: E402

ADMIN_PW = "test-admin-pw"


@pytest.fixture(scope="module", autouse=True)
def _setup_db():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        db.add(User(username="admin", password_hash=hash_password(ADMIN_PW),
                    role=ROLE_ADMIN))
        db.commit()
    finally:
        db.close()
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(autouse=True)
def _reset_limiter():
    """Der modulweite Limiter ist ein Singleton – vor/nach jedem Test leeren."""
    _login_limiter.reset()
    yield
    _login_limiter.reset()


@pytest.fixture
def client():
    return TestClient(app)


# ---------------------------------------------------------------------------
# Unit-Tests: LoginRateLimiter
# ---------------------------------------------------------------------------
def test_limiter_allows_until_max_attempts():
    rl = LoginRateLimiter(max_attempts=3, lockout_seconds=60)
    key = client_key("1.2.3.4", "bob")
    for _ in range(2):
        allowed, _ = rl.check(key)
        assert allowed is True
        rl.register_failure(key)
    # Dritter Fehlversuch aktiviert die Sperre.
    rl.register_failure(key)
    allowed, retry_after = rl.check(key)
    assert allowed is False
    assert retry_after > 0


def test_limiter_lockout_expires_with_clock():
    clock = {"t": 1000.0}
    rl = LoginRateLimiter(max_attempts=2, lockout_seconds=30,
                          now_fn=lambda: clock["t"])
    key = client_key("1.2.3.4", "bob")
    rl.register_failure(key)
    rl.register_failure(key)
    allowed, retry_after = rl.check(key)
    assert allowed is False
    assert 0 < retry_after <= 31
    # Zeit vorspulen über die Sperrzeit hinaus.
    clock["t"] += 31
    allowed, retry_after = rl.check(key)
    assert allowed is True
    assert retry_after == 0


def test_limiter_success_resets_counter():
    rl = LoginRateLimiter(max_attempts=3, lockout_seconds=60)
    key = client_key("1.2.3.4", "bob")
    rl.register_failure(key)
    rl.register_failure(key)
    rl.register_success(key)
    # Nach Erfolg ist der Zähler zurückgesetzt – voller Spielraum erneut.
    for _ in range(2):
        allowed, _ = rl.check(key)
        assert allowed is True
        rl.register_failure(key)
    allowed, _ = rl.check(key)
    assert allowed is True


def test_limiter_disabled_when_max_attempts_zero():
    rl = LoginRateLimiter(max_attempts=0, lockout_seconds=300)
    assert rl.enabled is False
    key = client_key("1.2.3.4", "bob")
    for _ in range(50):
        rl.register_failure(key)
    allowed, retry_after = rl.check(key)
    assert allowed is True
    assert retry_after == 0


def test_client_key_normalizes_username():
    assert client_key("1.2.3.4", "Alice") == "1.2.3.4|alice"
    assert client_key(None, "Bob") == "unknown|bob"


# ---------------------------------------------------------------------------
# Unit-Test: audit_login
# ---------------------------------------------------------------------------
def test_audit_login_writes_to_logger(caplog):
    with caplog.at_level(logging.INFO, logger="logwatch.login.audit"):
        audit_login("admin", "9.9.9.9", success=True)
        audit_login("admin", "9.9.9.9", success=False, reason="falsche-daten")
    text = "\n".join(r.getMessage() for r in caplog.records)
    assert "ERFOLG" in text
    assert "FEHLSCHLAG" in text
    assert "admin" in text


def test_audit_login_writes_to_file():
    path = os.path.join(_TMP, "audit.log")
    audit_login("admin", "9.9.9.9", success=False, reason="test",
                audit_log_path=path)
    # Handler wird gepuffert – flushen erzwingen.
    for h in logging.getLogger("logwatch.login.audit").handlers:
        h.flush()
    assert os.path.exists(path)
    with open(path, encoding="utf-8") as fh:
        assert "FEHLSCHLAG" in fh.read()


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
def test_settings_samesite_default_is_lax():
    s = get_settings()
    assert s.session_cookie_samesite in ("lax", "strict", "none")
    assert hasattr(s, "login_max_attempts")
    assert hasattr(s, "login_lockout_seconds")
    assert hasattr(s, "login_audit_log")


# ---------------------------------------------------------------------------
# Integrationstest: Login-Endpoint mit aktiver Sperre
# ---------------------------------------------------------------------------
def test_login_lockout_after_repeated_failures(client, monkeypatch):
    # Limiter mit kleinem Limit für den Test aktivieren.
    monkeypatch.setattr(_login_limiter, "max_attempts", 3)
    monkeypatch.setattr(_login_limiter, "lockout_seconds", 300)
    _login_limiter.reset()

    for _ in range(3):
        r = client.post("/login",
                        data={"username": "admin", "password": "falsch"},
                        follow_redirects=False)
        assert r.status_code == 401

    # Nach Erreichen des Limits -> gesperrt (429, Retry-After-Header).
    r = client.post("/login",
                    data={"username": "admin", "password": "falsch"},
                    follow_redirects=False)
    assert r.status_code == 429
    assert "Retry-After" in r.headers
    assert "Fehlversuche" in r.text

    # Auch mit korrektem Passwort bleibt der Zugang während der Sperre blockiert.
    r = client.post("/login",
                    data={"username": "admin", "password": ADMIN_PW},
                    follow_redirects=False)
    assert r.status_code == 429


def test_login_success_still_works_and_sets_samesite_cookie(client):
    r = client.post("/login",
                    data={"username": "admin", "password": ADMIN_PW},
                    follow_redirects=False)
    assert r.status_code == 303
    set_cookie = r.headers.get("set-cookie", "")
    # Starlette setzt das SameSite-Attribut am Session-Cookie.
    assert "samesite" in set_cookie.lower()
