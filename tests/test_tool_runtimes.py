"""Tests für die Werkzeug-Laufzeiten (Modell, Upload-Endpunkt, Anzeige, Mail).

Wie die übrigen Test-Dateien wird die Umgebung VOR dem Import der App gesetzt,
sodass eine isolierte SQLite-DB verwendet wird. SMTP-Versand wird gemockt – es
geht nie echter Netzwerkverkehr hinaus.
"""
from __future__ import annotations

import json
import os
import tempfile

import pytest

# --- Isolierte Testumgebung einrichten, bevor die App importiert wird ---
_TMP = tempfile.mkdtemp(prefix="logwatch_tool_test_")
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
    ROLE_ADMIN, Customer, Machine, SmtpSettings, ToolRuntime, User,
)

ADMIN_PW = "test-admin-pw"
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
    """Fängt JEDEN SMTP-Versand ab – nie echter Netzwerkverkehr."""
    sent = []

    def _fake_send(config, to_email, subject, html_body):
        sent.append({"to": to_email, "subject": subject, "html": html_body})
        return True, ""

    monkeypatch.setattr(mailer, "send_mail", _fake_send)
    return sent


@pytest.fixture(autouse=True)
def _clean_tables():
    yield
    db = SessionLocal()
    try:
        db.query(ToolRuntime).delete()
        db.query(Machine).delete()
        db.query(SmtpSettings).delete()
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


def _mk_customer(name="Tool GmbH", email="tool@t.de") -> int:
    db = SessionLocal()
    try:
        cust = Customer(name=name, email=email, notify_on_error=True)
        db.add(cust)
        db.commit()
        db.refresh(cust)
        return cust.id
    finally:
        db.close()


def _mk_machine(mid="M-1", customer_id=None, notify_tool_runtime=False):
    db = SessionLocal()
    try:
        db.add(Machine(machine_id=mid, company="Acme", customer_id=customer_id,
                       notify_tool_runtime=notify_tool_runtime))
        db.commit()
    finally:
        db.close()


def _set_smtp():
    admin = _admin()
    admin.post("/settings/smtp", data={
        "host": "smtp.example.com", "port": "587", "username": "u",
        "password": "pw", "from_email": "x@example.com",
        "from_name": "LW", "security": "starttls"}, follow_redirects=False)


# ==========================================================================
# (a) Authentifizierung
# ==========================================================================
def test_upload_requires_token():
    c = TestClient(app)
    r = c.post("/api/v1/tool-runtimes", json={"machine_id": "M-1", "tools": []})
    assert r.status_code == 401


def test_upload_wrong_token():
    c = TestClient(app)
    r = c.post("/api/v1/tool-runtimes", json={"machine_id": "M-1", "tools": []},
               headers={"X-Upload-Token": "falsch"})
    assert r.status_code == 401


def test_upload_missing_machine_id():
    c = TestClient(app)
    r = c.post("/api/v1/tool-runtimes", json={"tools": []},
               headers={"X-Upload-Token": TOKEN})
    assert r.status_code == 400


# ==========================================================================
# (b) UPSERT-Verhalten + Overrun-Erkennung
# ==========================================================================
def test_upload_stores_and_detects_overrun():
    c = TestClient(app)
    payload = {
        "machine_id": "M-1", "company": "Acme",
        "tools": [
            {"tool_no": 1, "type": 13, "act_runtime_s": 100, "max_runtime_s": 200},
            {"tool_no": 14, "type": 14, "act_runtime_s": 97822,
             "max_runtime_s": 36000, "avg_time_per_unit_s": 0, "diameter": 12.0},
        ],
    }
    r = c.post("/api/v1/tool-runtimes", json=payload,
               headers={"X-Upload-Token": TOKEN})
    assert r.status_code == 201
    body = r.json()
    assert body["stored"] == 2
    assert body["overruns"] == [14]

    db = SessionLocal()
    try:
        rows = db.execute(
            select(ToolRuntime).where(ToolRuntime.machine_id == "M-1")
            .order_by(ToolRuntime.tool_no)).scalars().all()
        assert len(rows) == 2
        assert rows[1].tool_no == 14
        assert rows[1].act_runtime_s == 97822
        assert rows[1].diameter == 12.0
        assert rows[1].is_overrun is True
        assert rows[0].is_overrun is False
    finally:
        db.close()


def test_upload_upserts_by_tool_no():
    c = TestClient(app)
    c.post("/api/v1/tool-runtimes",
           json={"machine_id": "M-2", "tools": [
               {"tool_no": 5, "act_runtime_s": 10, "max_runtime_s": 100}]},
           headers={"X-Upload-Token": TOKEN})
    # Zweiter Upload mit gleicher tool_no → UPDATE, nicht INSERT.
    c.post("/api/v1/tool-runtimes",
           json={"machine_id": "M-2", "tools": [
               {"tool_no": 5, "act_runtime_s": 999, "max_runtime_s": 100}]},
           headers={"X-Upload-Token": TOKEN})
    db = SessionLocal()
    try:
        rows = db.execute(
            select(ToolRuntime).where(ToolRuntime.machine_id == "M-2")).scalars().all()
        assert len(rows) == 1
        assert rows[0].act_runtime_s == 999
    finally:
        db.close()


def test_upload_robust_to_missing_optional_fields():
    c = TestClient(app)
    r = c.post("/api/v1/tool-runtimes",
               json={"machine_id": "M-3", "tools": [{"tool_no": 0}]},
               headers={"X-Upload-Token": TOKEN})
    assert r.status_code == 201
    assert r.json()["stored"] == 1


def test_upload_tools_must_be_list():
    c = TestClient(app)
    r = c.post("/api/v1/tool-runtimes",
               json={"machine_id": "M-4", "tools": "nope"},
               headers={"X-Upload-Token": TOKEN})
    assert r.status_code == 400


# ==========================================================================
# (c) Modell-Eigenschaften
# ==========================================================================
def test_model_properties():
    t = ToolRuntime(machine_id="X", tool_no=1, act_runtime_s=150,
                    max_runtime_s=100)
    assert t.is_overrun is True
    assert t.usage_percent == 150
    t2 = ToolRuntime(machine_id="X", tool_no=2, act_runtime_s=50,
                     max_runtime_s=0)
    assert t2.is_overrun is False
    assert t2.usage_percent is None


# ==========================================================================
# (d) Anzeige auf der Maschinen-Detailseite
# ==========================================================================
def test_detail_page_renders_runtime_section():
    _mk_machine("M-DET")
    c = TestClient(app)
    c.post("/api/v1/tool-runtimes",
           json={"machine_id": "M-DET", "tools": [
               {"tool_no": 14, "type": 14, "act_runtime_s": 97822,
                "max_runtime_s": 36000}]},
           headers={"X-Upload-Token": TOKEN})
    admin = _admin()
    r = admin.get("/machines/M-DET")
    assert r.status_code == 200
    assert "Werkzeug-Laufzeiten" in r.text
    assert "27:10:22" in r.text  # 97822s → HH:MM:SS
    assert "überschritten" in r.text


def test_detail_page_no_runtime_data():
    _mk_machine("M-EMPTY")
    admin = _admin()
    r = admin.get("/machines/M-EMPTY")
    assert r.status_code == 200
    assert "Noch keine Laufzeitdaten übertragen." in r.text


# ==========================================================================
# (e) Toggle + optionale E-Mail bei Überschreitung
# ==========================================================================
def test_toggle_notify_flag():
    _mk_machine("M-TOG")
    admin = _admin()
    r = admin.post("/machines/M-TOG/notify-tool-runtime",
                   data={"notify_tool_runtime": "1"}, follow_redirects=False)
    assert r.status_code == 303
    db = SessionLocal()
    try:
        m = db.get(Machine, "M-TOG")
        assert m.notify_tool_runtime is True
    finally:
        db.close()
    # Wieder aus
    admin.post("/machines/M-TOG/notify-tool-runtime", data={},
               follow_redirects=False)
    db = SessionLocal()
    try:
        assert db.get(Machine, "M-TOG").notify_tool_runtime is False
    finally:
        db.close()


def test_overrun_sends_mail_when_enabled(_mock_smtp):
    cid = _mk_customer(email="notify@tool.de")
    _mk_machine("M-MAIL", customer_id=cid, notify_tool_runtime=True)
    _set_smtp()
    c = TestClient(app)
    r = c.post("/api/v1/tool-runtimes",
               json={"machine_id": "M-MAIL", "tools": [
                   {"tool_no": 14, "act_runtime_s": 97822, "max_runtime_s": 36000}]},
               headers={"X-Upload-Token": TOKEN})
    assert r.status_code == 201
    assert any(m["to"] == "notify@tool.de" for m in _mock_smtp)


def test_no_mail_when_flag_disabled(_mock_smtp):
    cid = _mk_customer(email="silent@tool.de")
    _mk_machine("M-NOMAIL", customer_id=cid, notify_tool_runtime=False)
    _set_smtp()
    c = TestClient(app)
    r = c.post("/api/v1/tool-runtimes",
               json={"machine_id": "M-NOMAIL", "tools": [
                   {"tool_no": 14, "act_runtime_s": 97822, "max_runtime_s": 36000}]},
               headers={"X-Upload-Token": TOKEN})
    assert r.status_code == 201
    assert _mock_smtp == []


def test_no_mail_without_overrun(_mock_smtp):
    cid = _mk_customer(email="ok@tool.de")
    _mk_machine("M-OK", customer_id=cid, notify_tool_runtime=True)
    _set_smtp()
    c = TestClient(app)
    r = c.post("/api/v1/tool-runtimes",
               json={"machine_id": "M-OK", "tools": [
                   {"tool_no": 1, "act_runtime_s": 10, "max_runtime_s": 100}]},
               headers={"X-Upload-Token": TOKEN})
    assert r.status_code == 201
    assert _mock_smtp == []
