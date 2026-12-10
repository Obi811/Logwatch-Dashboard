"""Tests für die vollständige (harte) Kundenlöschung (DSGVO Art. 17).

Prüft sowohl die Hilfsfunktion :func:`app.deletion.hard_delete_customer` als auch
den Admin-Endpoint ``POST /customers/{id}/delete-hard``. Außerdem wird bestätigt,
dass die bestehende Standardlöschung (SET NULL) unverändert bleibt.

Die Umgebung wird – wie in den übrigen Tests – VOR dem Import der App gesetzt,
sodass eine isolierte SQLite-DB verwendet wird.
"""
from __future__ import annotations

import os
import tempfile

import pytest

_TMP = tempfile.mkdtemp(prefix="logwatch_harddel_test_")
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
from app.deletion import hard_delete_customer  # noqa: E402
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


def _write_log(name="report.log") -> str:
    path = os.path.join(_TMP, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("ERROR irgendwas\n")
    return path


def _build_customer_with_data(*, with_logfile=True, with_comment=True,
                              with_fingerprint=True) -> dict:
    """Legt einen Kunden mit Maschine, Bericht, Kommentar, Fingerprint an."""
    db = SessionLocal()
    try:
        cust = Customer(name="Muster GmbH", email="info@muster.de")
        db.add(cust)
        db.flush()
        machine = Machine(machine_id="M-1", company="Muster", customer_id=cust.id)
        db.add(machine)
        db.flush()
        log_path = _write_log() if with_logfile else ""
        report = ErrorReport(machine_id="M-1", error_lines="ERROR x", error_count=1,
                             status="offen", log_path=log_path)
        db.add(report)
        db.flush()
        if with_comment:
            db.add(Comment(report_id=report.id, user_id=1, body="Notiz"))
        if with_fingerprint:
            db.add(HardwareFingerprint(machine_id="M-1", hardware_id="FP-1"))
        db.commit()
        return {"customer_id": cust.id, "report_id": report.id,
                "log_path": log_path}
    finally:
        db.close()


# ==========================================================================
# Hilfsfunktion hard_delete_customer
# ==========================================================================
def test_hard_delete_removes_everything():
    info = _build_customer_with_data()
    db = SessionLocal()
    try:
        cust = db.get(Customer, info["customer_id"])
        result = hard_delete_customer(db, cust)
    finally:
        db.close()

    assert result["machines_deleted"] == 1
    assert result["reports_deleted"] == 1
    assert result["logfiles_deleted"] == 1

    db = SessionLocal()
    try:
        assert db.get(Customer, info["customer_id"]) is None
        assert db.query(Machine).count() == 0
        assert db.query(ErrorReport).count() == 0
        assert db.query(Comment).count() == 0
        assert db.query(HardwareFingerprint).count() == 0
    finally:
        db.close()
    # Logdatei auf der Platte ist weg
    assert not os.path.isfile(info["log_path"])


def test_hard_delete_keeps_logfile_when_disabled():
    info = _build_customer_with_data()
    db = SessionLocal()
    try:
        cust = db.get(Customer, info["customer_id"])
        result = hard_delete_customer(db, cust, delete_logfiles=False)
    finally:
        db.close()
    assert result["logfiles_deleted"] == 0
    # Berichte sind weg, aber die Datei bleibt liegen
    assert os.path.isfile(info["log_path"])
    os.remove(info["log_path"])


def test_hard_delete_detaches_kunde_logins():
    info = _build_customer_with_data(with_logfile=False, with_comment=False,
                                     with_fingerprint=False)
    cid = info["customer_id"]
    db = SessionLocal()
    try:
        db.add(User(username="kunde1", password_hash=hash_password("x"),
                    role=ROLE_KUNDE, customer_id=cid))
        db.commit()
    finally:
        db.close()

    db = SessionLocal()
    try:
        cust = db.get(Customer, cid)
        result = hard_delete_customer(db, cust)
    finally:
        db.close()
    assert result["users_detached"] == 1

    db = SessionLocal()
    try:
        u = db.query(User).filter(User.username == "kunde1").one()
        assert u.customer_id is None  # entkoppelt, nicht gelöscht
    finally:
        db.close()


# ==========================================================================
# Endpoint POST /customers/{id}/delete-hard
# ==========================================================================
def test_hard_delete_route_requires_admin():
    info = _build_customer_with_data(with_logfile=False, with_comment=False,
                                     with_fingerprint=False)
    c = TestClient(app)
    r = c.post(f"/customers/{info['customer_id']}/delete-hard",
               follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/login"
    # Kunde ist noch da
    db = SessionLocal()
    try:
        assert db.get(Customer, info["customer_id"]) is not None
    finally:
        db.close()


def test_hard_delete_route_removes_customer():
    info = _build_customer_with_data()
    admin = _admin()
    r = admin.post(f"/customers/{info['customer_id']}/delete-hard",
                   follow_redirects=False)
    assert r.status_code == 303
    db = SessionLocal()
    try:
        assert db.get(Customer, info["customer_id"]) is None
        assert db.query(Machine).count() == 0
        assert db.query(ErrorReport).count() == 0
    finally:
        db.close()
    assert not os.path.isfile(info["log_path"])


def test_hard_delete_route_404_for_unknown():
    admin = _admin()
    r = admin.post("/customers/999999/delete-hard", follow_redirects=False)
    assert r.status_code == 404


# ==========================================================================
# Bestehende Standardlöschung (SET NULL) bleibt unverändert
# ==========================================================================
def test_soft_delete_still_sets_null():
    info = _build_customer_with_data(with_logfile=False, with_comment=False,
                                     with_fingerprint=False)
    admin = _admin()
    r = admin.post(f"/customers/{info['customer_id']}/delete",
                   follow_redirects=False)
    assert r.status_code == 303
    db = SessionLocal()
    try:
        assert db.get(Customer, info["customer_id"]) is None
        # Maschine bleibt erhalten, nur entkoppelt
        machine = db.get(Machine, "M-1")
        assert machine is not None
        assert machine.customer_id is None
        # Bericht bleibt erhalten
        assert db.query(ErrorReport).count() == 1
    finally:
        db.close()
