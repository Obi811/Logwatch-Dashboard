"""Tests für die Spindel-Laufzeiten (Modell, Upload-Endpunkt, Anzeige).

Analog zu ``test_tool_runtimes.py``: Die Testumgebung wird VOR dem Import der
App gesetzt, sodass eine isolierte SQLite-DB verwendet wird.
"""
from __future__ import annotations

import os
import tempfile

import pytest

# --- Isolierte Testumgebung einrichten, bevor die App importiert wird ---
_TMP = tempfile.mkdtemp(prefix="logwatch_spindle_test_")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{os.path.join(_TMP, 'test.db')}")
os.environ.setdefault("UPLOAD_TOKEN", "test-upload-token")
os.environ.setdefault("ADMIN_USER", "admin")
os.environ.setdefault("ADMIN_PASSWORD", "test-admin-pw")
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("UPLOAD_DIR", os.path.join(_TMP, "uploads"))
os.environ.setdefault("UPDATE_CHECK_ENABLED", "0")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.auth import hash_password  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import (  # noqa: E402
    ROLE_ADMIN, Customer, Machine, SmtpSettings,
    SpindleRuntime, SpindleSpeedRuntime, User,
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
def _clean_tables():
    yield
    db = SessionLocal()
    try:
        db.query(SpindleSpeedRuntime).delete()
        db.query(SpindleRuntime).delete()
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


def _mk_machine(mid="M-1", customer_id=None):
    db = SessionLocal()
    try:
        db.add(Machine(machine_id=mid, company="Acme", customer_id=customer_id))
        db.commit()
    finally:
        db.close()


_SAMPLE = {
    "machine_id": "M-1", "company": "Acme",
    "spindles": [{
        "spindle_no": 1,
        "total_runtime_s": 3010660,
        "speeds": [
            {"label": "6000", "runtime_s": 1954419},
            {"label": "13000", "runtime_s": 241596},
            {"label": "Unknown", "runtime_s": 909},
        ],
    }],
}


# ==========================================================================
# (a) Authentifizierung
# ==========================================================================
def test_upload_requires_token():
    c = TestClient(app)
    r = c.post("/api/v1/spindle-runtimes",
               json={"machine_id": "M-1", "spindles": []})
    assert r.status_code == 401


def test_upload_wrong_token():
    c = TestClient(app)
    r = c.post("/api/v1/spindle-runtimes",
               json={"machine_id": "M-1", "spindles": []},
               headers={"X-Upload-Token": "falsch"})
    assert r.status_code == 401


def test_upload_missing_machine_id():
    c = TestClient(app)
    r = c.post("/api/v1/spindle-runtimes", json={"spindles": []},
               headers={"X-Upload-Token": TOKEN})
    assert r.status_code == 400


def test_upload_spindles_not_a_list():
    c = TestClient(app)
    r = c.post("/api/v1/spindle-runtimes",
               json={"machine_id": "M-1", "spindles": "x"},
               headers={"X-Upload-Token": TOKEN})
    assert r.status_code == 400


# ==========================================================================
# (b) Speichern + UPSERT
# ==========================================================================
def test_upload_stores_spindle_and_speeds():
    c = TestClient(app)
    r = c.post("/api/v1/spindle-runtimes", json=_SAMPLE,
               headers={"X-Upload-Token": TOKEN})
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "ok"
    assert body["spindles_stored"] == 1
    assert body["speeds_stored"] == 3

    db = SessionLocal()
    try:
        rows = db.execute(
            select(SpindleRuntime).where(SpindleRuntime.machine_id == "M-1")
        ).scalars().all()
        assert len(rows) == 1
        assert rows[0].spindle_no == 1
        assert rows[0].total_runtime_s == 3010660

        speeds = db.execute(
            select(SpindleSpeedRuntime)
            .where(SpindleSpeedRuntime.machine_id == "M-1")
            .order_by(SpindleSpeedRuntime.runtime_s.desc())
        ).scalars().all()
        assert len(speeds) == 3
        assert speeds[0].speed_label == "6000"
        assert speeds[0].runtime_s == 1954419
        assert {s.speed_label for s in speeds} == {"6000", "13000", "Unknown"}
    finally:
        db.close()


def test_upload_auto_registers_machine():
    c = TestClient(app)
    r = c.post("/api/v1/spindle-runtimes",
               json={"machine_id": "M-NEW", "company": "NeuGmbH",
                     "spindles": [{"spindle_no": 1, "total_runtime_s": 100,
                                   "speeds": []}]},
               headers={"X-Upload-Token": TOKEN})
    assert r.status_code == 201
    db = SessionLocal()
    try:
        m = db.get(Machine, "M-NEW")
        assert m is not None
        assert m.company == "NeuGmbH"
    finally:
        db.close()


def test_upsert_replaces_total_and_speeds():
    c = TestClient(app)
    c.post("/api/v1/spindle-runtimes", json=_SAMPLE,
           headers={"X-Upload-Token": TOKEN})
    # Zweiter Upload: neuer Gesamtwert + andere Drehzahl-Zeilen.
    c.post("/api/v1/spindle-runtimes",
           json={"machine_id": "M-1", "spindles": [{
               "spindle_no": 1, "total_runtime_s": 9999,
               "speeds": [{"label": "8000", "runtime_s": 5000}],
           }]},
           headers={"X-Upload-Token": TOKEN})
    db = SessionLocal()
    try:
        rows = db.execute(
            select(SpindleRuntime).where(SpindleRuntime.machine_id == "M-1")
        ).scalars().all()
        assert len(rows) == 1
        assert rows[0].total_runtime_s == 9999  # überschrieben

        speeds = db.execute(
            select(SpindleSpeedRuntime).where(SpindleSpeedRuntime.machine_id == "M-1")
        ).scalars().all()
        # alte 3 Zeilen ersetzt durch genau 1 neue
        assert len(speeds) == 1
        assert speeds[0].speed_label == "8000"
        assert speeds[0].runtime_s == 5000
    finally:
        db.close()


def test_multiple_spindles():
    c = TestClient(app)
    r = c.post("/api/v1/spindle-runtimes",
               json={"machine_id": "M-MULTI", "spindles": [
                   {"spindle_no": 1, "total_runtime_s": 100,
                    "speeds": [{"label": "6000", "runtime_s": 60}]},
                   {"spindle_no": 2, "total_runtime_s": 200,
                    "speeds": [{"label": "8000", "runtime_s": 120}]},
               ]},
               headers={"X-Upload-Token": TOKEN})
    assert r.status_code == 201
    assert r.json()["spindles_stored"] == 2
    assert r.json()["speeds_stored"] == 2
    db = SessionLocal()
    try:
        rows = db.execute(
            select(SpindleRuntime).where(SpindleRuntime.machine_id == "M-MULTI")
            .order_by(SpindleRuntime.spindle_no)
        ).scalars().all()
        assert [x.spindle_no for x in rows] == [1, 2]
    finally:
        db.close()


# ==========================================================================
# (c) Anzeige
# ==========================================================================
def test_detail_page_renders_spindle_section():
    _mk_machine("M-DET")
    c = TestClient(app)
    c.post("/api/v1/spindle-runtimes",
           json={"machine_id": "M-DET", "spindles": [{
               "spindle_no": 1, "total_runtime_s": 3010660,
               "speeds": [{"label": "6000", "runtime_s": 1954419},
                          {"label": "Unknown", "runtime_s": 909}],
           }]},
           headers={"X-Upload-Token": TOKEN})
    admin = _admin()
    r = admin.get("/machines/M-DET")
    assert r.status_code == 200
    assert "Spindel-Laufzeiten" in r.text
    assert "Spindel 1" in r.text
    assert "836:17:40" in r.text  # 3010660s → HH:MM:SS
    assert "min⁻¹" in r.text      # Drehzahl-Formatierung
    assert "Unbekannt" in r.text  # Unknown → Unbekannt


def test_detail_page_no_spindle_data():
    _mk_machine("M-EMPTY")
    admin = _admin()
    r = admin.get("/machines/M-EMPTY")
    assert r.status_code == 200
    assert "Noch keine Spindel-Laufzeiten empfangen." in r.text


# ==========================================================================
# (d) Cascade-Delete
# ==========================================================================
def test_cascade_delete_removes_spindle_rows():
    c = TestClient(app)
    c.post("/api/v1/spindle-runtimes", json=_SAMPLE,
           headers={"X-Upload-Token": TOKEN})
    db = SessionLocal()
    try:
        m = db.get(Machine, "M-1")
        db.delete(m)
        db.commit()
        assert db.execute(
            select(SpindleRuntime).where(SpindleRuntime.machine_id == "M-1")
        ).scalars().all() == []
        assert db.execute(
            select(SpindleSpeedRuntime).where(SpindleSpeedRuntime.machine_id == "M-1")
        ).scalars().all() == []
    finally:
        db.close()
