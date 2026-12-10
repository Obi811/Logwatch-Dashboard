"""Tests für den Datenexport (Betroffenenauskunft / Portabilität, DSGVO Art. 15/20).

Prüft die Hilfsfunktionen in :mod:`app.export_data` sowie die Admin-Endpoints
``GET /customers/{id}/export(.csv)`` und ``GET /machines/{id}/export``.
"""
from __future__ import annotations

import csv
import io
import json
import os
import tempfile

import pytest

_TMP = tempfile.mkdtemp(prefix="logwatch_export_test_")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{os.path.join(_TMP, 'test.db')}")
os.environ.setdefault("UPLOAD_TOKEN", "test-upload-token")
os.environ.setdefault("ADMIN_USER", "admin")
os.environ.setdefault("ADMIN_PASSWORD", "test-admin-pw")
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("UPLOAD_DIR", os.path.join(_TMP, "uploads"))
os.environ.setdefault("UPDATE_CHECK_ENABLED", "0")

from fastapi.testclient import TestClient  # noqa: E402

from app import export_data  # noqa: E402
from app.auth import hash_password  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import (  # noqa: E402
    ROLE_ADMIN, ROLE_KUNDE,
    Comment, Customer, ErrorReport, HardwareFingerprint, Machine, User,
)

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
def _clean_tables():
    yield
    db = SessionLocal()
    try:
        db.query(Comment).delete()
        db.query(ErrorReport).delete()
        db.query(HardwareFingerprint).delete()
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


def _seed() -> dict:
    """Legt Kunde + Login + Maschine + Bericht (mit Kommentar) + Fingerprint an."""
    db = SessionLocal()
    try:
        cust = Customer(name="Muster GmbH", email="info@muster.de",
                        contact="Frau Muster", note="VIP")
        db.add(cust)
        db.flush()
        db.add(User(username="kunde1", password_hash=hash_password("x"),
                    role=ROLE_KUNDE, customer_id=cust.id))
        machine = Machine(machine_id="M-1", company="Muster", customer_id=cust.id)
        db.add(machine)
        db.flush()
        report = ErrorReport(machine_id="M-1", hostname="PC-01", hardware_id="HW-9",
                             error_lines="ERROR x", error_count=2, status="offen")
        db.add(report)
        db.flush()
        db.add(Comment(report_id=report.id, user_id=1, body="geprüft"))
        db.add(HardwareFingerprint(machine_id="M-1", hardware_id="HW-9",
                                   hostname="PC-01"))
        db.commit()
        return {"customer_id": cust.id, "report_id": report.id}
    finally:
        db.close()


# ==========================================================================
# Hilfsfunktionen
# ==========================================================================
def test_export_customer_structure():
    info = _seed()
    db = SessionLocal()
    try:
        data = export_data.export_customer(db, info["customer_id"])
    finally:
        db.close()
    assert data["export_type"] == "customer"
    assert data["customer"]["name"] == "Muster GmbH"
    assert data["customer"]["email"] == "info@muster.de"
    # Login erscheint ohne Passwort-Hash
    assert len(data["logins"]) == 1
    assert data["logins"][0]["username"] == "kunde1"
    assert "password_hash" not in data["logins"][0]
    # Maschine + Bericht + Kommentar + Fingerprint
    assert len(data["machines"]) == 1
    m = data["machines"][0]
    assert m["machine_id"] == "M-1"
    assert len(m["fingerprints"]) == 1
    assert len(m["reports"]) == 1
    assert m["reports"][0]["hostname"] == "PC-01"
    assert m["reports"][0]["comments"][0]["body"] == "geprüft"
    assert m["reports"][0]["comments"][0]["author"] == "admin"


def test_export_customer_unknown_returns_none():
    db = SessionLocal()
    try:
        assert export_data.export_customer(db, 999999) is None
    finally:
        db.close()


def test_export_machine_structure():
    _seed()
    db = SessionLocal()
    try:
        data = export_data.export_machine(db, "M-1")
    finally:
        db.close()
    assert data["export_type"] == "machine"
    assert data["machine"]["machine_id"] == "M-1"
    assert len(data["machine"]["reports"]) == 1


def test_reports_to_csv():
    info = _seed()
    db = SessionLocal()
    try:
        data = export_data.export_customer(db, info["customer_id"])
    finally:
        db.close()
    csv_text = export_data.reports_to_csv(data)
    rows = list(csv.DictReader(io.StringIO(csv_text)))
    assert len(rows) == 1
    assert rows[0]["machine_id"] == "M-1"
    assert rows[0]["hostname"] == "PC-01"
    assert rows[0]["comment_count"] == "1"


# ==========================================================================
# Endpoints
# ==========================================================================
def test_export_json_route_requires_admin():
    info = _seed()
    c = TestClient(app)
    r = c.get(f"/customers/{info['customer_id']}/export", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/login"


def test_export_json_route_downloads():
    info = _seed()
    admin = _admin()
    r = admin.get(f"/customers/{info['customer_id']}/export")
    assert r.status_code == 200
    assert "application/json" in r.headers["content-type"]
    assert "attachment" in r.headers["content-disposition"]
    payload = json.loads(r.content.decode("utf-8"))
    assert payload["customer"]["name"] == "Muster GmbH"


def test_export_csv_route_downloads():
    info = _seed()
    admin = _admin()
    r = admin.get(f"/customers/{info['customer_id']}/export.csv")
    assert r.status_code == 200
    assert "text/csv" in r.headers["content-type"]
    assert "attachment" in r.headers["content-disposition"]
    assert "machine_id" in r.text


def test_export_machine_route_downloads():
    _seed()
    admin = _admin()
    r = admin.get("/machines/M-1/export")
    assert r.status_code == 200
    payload = json.loads(r.content.decode("utf-8"))
    assert payload["machine"]["machine_id"] == "M-1"


def test_export_route_404_for_unknown_customer():
    admin = _admin()
    r = admin.get("/customers/999999/export")
    assert r.status_code == 404
