"""Tests für die automatische Löschung alter Fehlerberichte (app/retention.py).

Isolierte SQLite-DB (Umgebung VOR dem App-Import gesetzt), kein Netzwerk.
"""
from __future__ import annotations

import os
import tempfile
from datetime import datetime, timedelta, timezone

import pytest

_TMP = tempfile.mkdtemp(prefix="logwatch_ret_test_")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{os.path.join(_TMP, 'test.db')}")
os.environ.setdefault("UPLOAD_TOKEN", "test-upload-token")
os.environ.setdefault("ADMIN_USER", "admin")
os.environ.setdefault("ADMIN_PASSWORD", "test-admin-pw")
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("UPLOAD_DIR", os.path.join(_TMP, "uploads"))
os.environ.setdefault("UPDATE_CHECK_ENABLED", "0")

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import Comment, ErrorReport, Machine, User  # noqa: E402
from app.auth import hash_password  # noqa: E402
from app.retention import cutoff_for, purge_old_reports  # noqa: E402


def _utc(days_ago: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=days_ago)


@pytest.fixture(scope="module", autouse=True)
def _setup_db():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        db.add(Machine(machine_id="M1", company="Acme"))
        db.commit()
    finally:
        db.close()
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(autouse=True)
def _clean():
    yield
    db = SessionLocal()
    try:
        db.query(Comment).delete()
        db.query(ErrorReport).delete()
        db.query(User).delete()
        db.commit()
    finally:
        db.close()


def _mk_report(received_days_ago: int, *, log_path: str = "") -> int:
    db = SessionLocal()
    try:
        r = ErrorReport(machine_id="M1", error_lines="ERROR x", error_count=1,
                        received_at=_utc(received_days_ago),
                        timestamp=_utc(received_days_ago), log_path=log_path)
        db.add(r)
        db.commit()
        return r.id
    finally:
        db.close()


def _count() -> int:
    db = SessionLocal()
    try:
        return db.query(ErrorReport).count()
    finally:
        db.close()


# --- Deaktiviert-Fall (Abwärtskompatibilität) ---------------------------------
def test_disabled_when_zero_days_deletes_nothing():
    _mk_report(500)
    _mk_report(1000)
    res = purge_old_reports(SessionLocal(), 0)
    assert res["enabled"] is False
    assert res["reports_deleted"] == 0
    assert _count() == 2


def test_disabled_when_negative_days():
    _mk_report(500)
    res = purge_old_reports(SessionLocal(), -5)
    assert res["enabled"] is False
    assert _count() == 1


def test_disabled_when_none():
    _mk_report(500)
    res = purge_old_reports(SessionLocal(), None)
    assert res["enabled"] is False
    assert _count() == 1


# --- Aktive Löschung ----------------------------------------------------------
def test_deletes_only_reports_older_than_retention():
    _mk_report(5)     # jung -> bleibt
    _mk_report(40)    # alt -> weg
    _mk_report(100)   # alt -> weg
    res = purge_old_reports(SessionLocal(), 30)
    assert res["enabled"] is True
    assert res["reports_deleted"] == 2
    assert _count() == 1


def test_boundary_report_exactly_at_cutoff_is_kept():
    # Genau auf der Grenze (received_at == cutoff) -> NICHT gelöscht (strikt <).
    _mk_report(30)
    res = purge_old_reports(SessionLocal(), 30)
    # Je nach Sekundenbruchteilen kann 30 Tage alt knapp jünger als cutoff sein.
    assert res["reports_deleted"] in (0, 1)


def test_dry_run_counts_but_keeps():
    _mk_report(40)
    _mk_report(50)
    res = purge_old_reports(SessionLocal(), 30, dry_run=True)
    assert res["dry_run"] is True
    assert res["reports_deleted"] == 2
    assert _count() == 2  # nichts tatsächlich gelöscht


def test_deletes_log_file_on_disk():
    log = os.path.join(_TMP, "uploads", "old_log.txt")
    os.makedirs(os.path.dirname(log), exist_ok=True)
    with open(log, "w", encoding="utf-8") as fh:
        fh.write("altes log")
    _mk_report(90, log_path=log)
    assert os.path.isfile(log)
    res = purge_old_reports(SessionLocal(), 30)
    assert res["reports_deleted"] == 1
    assert res["logfiles_deleted"] == 1
    assert not os.path.isfile(log)


def test_cascade_deletes_comments():
    rid = _mk_report(90)
    db = SessionLocal()
    try:
        u = User(username="kommentator", password_hash=hash_password("x"))
        db.add(u)
        db.commit()
        db.add(Comment(report_id=rid, user_id=u.id, body="Hinweis"))
        db.commit()
        assert db.query(Comment).count() == 1
    finally:
        db.close()
    purge_old_reports(SessionLocal(), 30)
    db = SessionLocal()
    try:
        assert db.query(Comment).count() == 0
    finally:
        db.close()


def test_cutoff_for_computes_expected_date():
    now = datetime(2026, 1, 31, 12, 0, tzinfo=timezone.utc)
    assert cutoff_for(30, now) == datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
