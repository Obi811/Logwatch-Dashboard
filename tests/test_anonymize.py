"""Tests für die Log-/Daten-Anonymisierung (DSGVO Datenminimierung, Art. 5).

Prüft die reinen Funktionen in :mod:`app.anonymize` sowie den Bulk-Lauf über
gespeicherte Berichte. Die Umgebung wird vor dem App-Import gesetzt.
"""
from __future__ import annotations

import os
import tempfile

import pytest

_TMP = tempfile.mkdtemp(prefix="logwatch_anon_test_")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{os.path.join(_TMP, 'test.db')}")
os.environ.setdefault("UPLOAD_TOKEN", "test-upload-token")
os.environ.setdefault("ADMIN_USER", "admin")
os.environ.setdefault("ADMIN_PASSWORD", "test-admin-pw")
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("UPLOAD_DIR", os.path.join(_TMP, "uploads"))
os.environ.setdefault("UPDATE_CHECK_ENABLED", "0")

from app import anonymize  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import ErrorReport, HardwareFingerprint, Machine  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def _setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(autouse=True)
def _clean_tables():
    yield
    db = SessionLocal()
    try:
        db.query(ErrorReport).delete()
        db.query(HardwareFingerprint).delete()
        db.query(Machine).delete()
        db.commit()
    finally:
        db.close()


# ==========================================================================
# anonymize_text
# ==========================================================================
def test_anonymize_windows_username_path():
    txt = r"Fehler in C:\Users\MaxMustermann\AppData\Local\app.log"
    out = anonymize.anonymize_text(txt)
    assert "MaxMustermann" not in out
    assert r"C:\Users\<anonymisiert>" in out
    # Der restliche Pfad bleibt erhalten
    assert "AppData" in out


def test_anonymize_unix_home_path():
    out = anonymize.anonymize_text("open /home/alice/data/x failed")
    assert "alice" not in out
    assert "/home/<anonymisiert>" in out


def test_anonymize_ip_and_email():
    out = anonymize.anonymize_text("conn 192.168.0.42 user bob@example.com down")
    assert "192.168.0.42" not in out
    assert "bob@example.com" not in out
    assert "<ip-anonymisiert>" in out
    assert "<mail-anonymisiert>" in out


def test_anonymize_categories_can_be_disabled():
    txt = "ip 10.0.0.1 mail a@b.de user C:\\Users\\Joe\\x"
    out = anonymize.anonymize_text(txt, ips=False, emails=False, usernames=False)
    assert out == txt  # nichts geändert


def test_anonymize_text_handles_none_and_empty():
    assert anonymize.anonymize_text(None) == ""
    assert anonymize.anonymize_text("") == ""


# ==========================================================================
# pseudonymize
# ==========================================================================
def test_pseudonymize_is_deterministic_and_salted():
    a1 = anonymize.pseudonymize("PC-01", salt="s")
    a2 = anonymize.pseudonymize("PC-01", salt="s")
    a3 = anonymize.pseudonymize("PC-01", salt="other")
    assert a1 == a2            # deterministisch
    assert a1 != a3            # salzabhängig
    assert "PC-01" not in a1   # Klartext nicht enthalten
    assert anonymize.pseudonymize("", salt="s") == ""


def test_anonymize_report_fields_defaults():
    fields = anonymize.anonymize_report_fields(
        hostname="PC-01",
        error_lines=r"err C:\Users\Jim\a 1.2.3.4",
        hardware_id="HW-1", teamviewer_id="TV-1", salt="s")
    assert fields["hostname"].startswith("host-")
    assert "Jim" not in fields["error_lines"]
    assert "1.2.3.4" not in fields["error_lines"]
    # Hardware standardmäßig unverändert
    assert fields["hardware_id"] == "HW-1"
    assert fields["teamviewer_id"] == "TV-1"


def test_anonymize_report_fields_pseudonymize_hardware():
    fields = anonymize.anonymize_report_fields(
        hostname="PC-01", error_lines="x",
        hardware_id="HW-1", teamviewer_id="TV-1", salt="s",
        pseudonymize_hardware=True)
    assert fields["hardware_id"].startswith("hw-")
    assert fields["teamviewer_id"].startswith("tv-")


# ==========================================================================
# anonymize_stored_reports (Bulk)
# ==========================================================================
def _seed_report():
    db = SessionLocal()
    try:
        db.add(Machine(machine_id="M-1", company="Acme"))
        db.add(ErrorReport(
            machine_id="M-1", hostname="PC-01", hardware_id="HW-1",
            teamviewer_id="TV-1",
            error_lines=r"err C:\Users\Jim\a from 1.2.3.4",
            error_count=1, status="offen"))
        db.add(HardwareFingerprint(machine_id="M-1", hardware_id="HW-1",
                                   hostname="PC-01"))
        db.commit()
    finally:
        db.close()


def test_bulk_anonymize_changes_reports():
    _seed_report()
    db = SessionLocal()
    try:
        result = anonymize.anonymize_stored_reports(db, salt="s")
    finally:
        db.close()
    assert result["reports_total"] == 1
    assert result["reports_changed"] == 1
    assert result["fingerprints_changed"] == 1

    db = SessionLocal()
    try:
        r = db.query(ErrorReport).one()
        assert "Jim" not in r.error_lines
        assert "1.2.3.4" not in r.error_lines
        assert r.hostname.startswith("host-")
        # Hardware bleibt (Default)
        assert r.hardware_id == "HW-1"
    finally:
        db.close()


def test_bulk_anonymize_dry_run_changes_nothing():
    _seed_report()
    db = SessionLocal()
    try:
        result = anonymize.anonymize_stored_reports(db, salt="s", dry_run=True)
    finally:
        db.close()
    assert result["reports_changed"] == 1
    db = SessionLocal()
    try:
        r = db.query(ErrorReport).one()
        assert "Jim" in r.error_lines  # unverändert
        assert r.hostname == "PC-01"
    finally:
        db.close()
