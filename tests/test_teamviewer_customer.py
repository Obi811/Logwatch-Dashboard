"""Tests für die TeamViewer-ID (Maschine) und die Techniker-Funktionen
(Kundensuche + Kunden-Detailseite mit Maschinen-Navigation).

Wie die übrigen Test-Dateien wird die Umgebung VOR dem Import der App gesetzt,
sodass eine isolierte SQLite-DB verwendet wird.
"""
from __future__ import annotations

import os
import tempfile

import pytest

# --- Isolierte Testumgebung einrichten, bevor die App importiert wird ---
_TMP = tempfile.mkdtemp(prefix="logwatch_tv_test_")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{os.path.join(_TMP, 'test.db')}")
os.environ.setdefault("UPLOAD_TOKEN", "test-upload-token")
os.environ.setdefault("ADMIN_USER", "admin")
os.environ.setdefault("ADMIN_PASSWORD", "test-admin-pw")
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("UPLOAD_DIR", os.path.join(_TMP, "uploads"))
os.environ.setdefault("UPDATE_CHECK_ENABLED", "0")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app import mailer  # noqa: E402
from app.auth import hash_password  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import (  # noqa: E402
    ROLE_ADMIN, ROLE_KUNDE, Customer, Machine, User,
)

ADMIN_PW = "test-admin-pw"
KUNDE_PW = "kunde-passwort-123"
TOKEN = "test-upload-token"


@pytest.fixture(scope="module", autouse=True)
def _setup_db():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.scalar(select(User).where(User.username == "admin")) is None:
            db.add(User(username="admin", password_hash=hash_password(ADMIN_PW),
                        role=ROLE_ADMIN))
            db.commit()
    finally:
        db.close()
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(autouse=True)
def _mock_smtp(monkeypatch):
    def _fake_send(config, to_email, subject, html_body):
        return True, ""
    monkeypatch.setattr(mailer, "send_mail", _fake_send)


@pytest.fixture(autouse=True)
def _clean_tables():
    yield
    db = SessionLocal()
    try:
        db.query(Machine).delete()
        db.query(User).filter(User.username != "admin").delete()
        db.query(Customer).delete()
        db.commit()
    finally:
        db.close()


def _admin() -> TestClient:
    c = TestClient(app)
    r = c.post("/login", data={"username": "admin", "password": ADMIN_PW},
               follow_redirects=False)
    assert r.status_code == 303
    return c


def _mk_customer(name="Muster GmbH", email="info@muster.de", contact="") -> int:
    db = SessionLocal()
    try:
        c = Customer(name=name, email=email, contact=contact)
        db.add(c)
        db.commit()
        return c.id
    finally:
        db.close()


def _mk_machine(machine_id, customer_id=None, company="Acme", teamviewer_id="") -> None:
    db = SessionLocal()
    try:
        db.add(Machine(machine_id=machine_id, company=company,
                       customer_id=customer_id, teamviewer_id=teamviewer_id))
        db.commit()
    finally:
        db.close()


def _tv_of(machine_id: str) -> str:
    db = SessionLocal()
    try:
        m = db.get(Machine, machine_id)
        return m.teamviewer_id if m else ""
    finally:
        db.close()


# ==========================================================================
# TeamViewer-ID an der Maschine
# ==========================================================================
def test_machine_detail_shows_teamviewer_id():
    _mk_machine("M-TV1", teamviewer_id="123 456 789")
    c = _admin()
    r = c.get("/machines/M-TV1")
    assert r.status_code == 200
    assert "TeamViewer-ID" in r.text
    assert "123 456 789" in r.text


def test_machine_list_shows_teamviewer_column():
    _mk_machine("M-TV2", teamviewer_id="987 654 321")
    c = _admin()
    r = c.get("/machines")
    assert r.status_code == 200
    assert "TeamViewer-ID" in r.text
    assert "987 654 321" in r.text


def test_admin_can_set_and_clear_teamviewer_id():
    _mk_machine("M-TV3")
    c = _admin()
    r = c.post("/machines/M-TV3/teamviewer-id",
               data={"teamviewer_id": "111 222 333"}, follow_redirects=False)
    assert r.status_code == 303
    assert _tv_of("M-TV3") == "111 222 333"
    # Leeren = entfernen
    r = c.post("/machines/M-TV3/teamviewer-id",
               data={"teamviewer_id": ""}, follow_redirects=False)
    assert r.status_code == 303
    assert _tv_of("M-TV3") == ""


def test_set_teamviewer_id_requires_admin():
    _mk_machine("M-TV4")
    c = TestClient(app)  # nicht eingeloggt
    r = c.post("/machines/M-TV4/teamviewer-id",
               data={"teamviewer_id": "x"}, follow_redirects=False)
    assert r.status_code in (302, 303)
    assert r.headers["location"] == "/login"
    assert _tv_of("M-TV4") == ""


# ==========================================================================
# TeamViewer-ID über die Upload-API an der Maschine setzen
# ==========================================================================
def test_report_upload_sets_machine_teamviewer_id():
    c = TestClient(app)
    r = c.post("/api/v1/reports",
               data={"payload": '{"machine_id": "M-UP1", "teamviewer_id": "500 600 700"}'},
               headers={"X-Upload-Token": TOKEN})
    assert r.status_code in (200, 201)
    assert _tv_of("M-UP1") == "500 600 700"


def test_tool_runtimes_upload_sets_machine_teamviewer_id():
    c = TestClient(app)
    r = c.post("/api/v1/tool-runtimes",
               json={"machine_id": "M-UP2", "teamviewer_id": "1 2 3", "tools": []},
               headers={"X-Upload-Token": TOKEN})
    assert r.status_code == 201
    assert _tv_of("M-UP2") == "1 2 3"


def test_spindle_runtimes_upload_sets_machine_teamviewer_id():
    c = TestClient(app)
    r = c.post("/api/v1/spindle-runtimes",
               json={"machine_id": "M-UP3", "teamviewer_id": "9 8 7", "spindles": []},
               headers={"X-Upload-Token": TOKEN})
    assert r.status_code == 201
    assert _tv_of("M-UP3") == "9 8 7"


def test_upload_does_not_overwrite_teamviewer_with_empty():
    _mk_machine("M-UP4", teamviewer_id="keep me")
    c = TestClient(app)
    r = c.post("/api/v1/tool-runtimes",
               json={"machine_id": "M-UP4", "tools": []},
               headers={"X-Upload-Token": TOKEN})
    assert r.status_code == 201
    assert _tv_of("M-UP4") == "keep me"


# ==========================================================================
# Kundensuche + Kunden-Detailseite
# ==========================================================================
def test_customer_search_filters_by_name():
    _mk_customer(name="Alpha Werke", email="a@alpha.de")
    _mk_customer(name="Beta Bau", email="b@beta.de")
    c = _admin()
    r = c.get("/customers", params={"q": "alpha"})
    assert r.status_code == 200
    assert "Alpha Werke" in r.text
    assert "Beta Bau" not in r.text


def test_customer_search_filters_by_email():
    _mk_customer(name="Gamma", email="kontakt@gamma-gmbh.de")
    _mk_customer(name="Delta", email="info@delta.de")
    c = _admin()
    r = c.get("/customers", params={"q": "gamma-gmbh"})
    assert r.status_code == 200
    assert "Gamma" in r.text
    assert "Delta" not in r.text


def test_customer_detail_lists_machines_with_links():
    cid = _mk_customer(name="Epsilon GmbH")
    _mk_machine("M-C1", customer_id=cid, teamviewer_id="42 42 42")
    _mk_machine("M-C2", customer_id=cid)
    c = _admin()
    r = c.get(f"/customers/{cid}")
    assert r.status_code == 200
    assert "Epsilon GmbH" in r.text
    assert "/machines/M-C1" in r.text
    assert "/machines/M-C2" in r.text
    assert "42 42 42" in r.text


def test_customer_detail_requires_admin():
    cid = _mk_customer(name="Zeta")
    c = TestClient(app)  # nicht eingeloggt
    r = c.get(f"/customers/{cid}", follow_redirects=False)
    assert r.status_code in (302, 303)
    assert r.headers["location"] == "/login"


def test_customer_detail_404_for_unknown():
    c = _admin()
    r = c.get("/customers/99999")
    assert r.status_code == 404
