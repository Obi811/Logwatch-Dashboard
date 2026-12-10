"""Automatische Löschung alter Fehlerberichte (DSGVO-Löschkonzept, Art. 5/17).

Entfernt Fehlerberichte (``error_reports``), die älter als eine konfigurierbare
Aufbewahrungsfrist sind, inklusive der zugehörigen Logdateien auf der Platte und
der kaskadierend verknüpften Kommentare (über das ORM-``cascade``).

Als Alter gilt der **Eingangszeitpunkt** (``received_at``) – also wann der Bericht
im Dashboard gespeichert wurde. Das entspricht dem Auslöser „nach Upload" aus dem
Löschkonzept und ist unabhängig von einer eventuell abweichenden Client-Uhr
(``timestamp``).

Die Frist kommt standardmäßig aus ``ERROR_REPORT_RETENTION_DAYS``
(siehe :mod:`app.settings`). **0 = deaktiviert / unbegrenzt** → es wird nichts
gelöscht; damit bleibt das bestehende Verhalten unverändert.

Vorgesehen für einen externen Cronjob bzw. einen systemd-Timer (KEIN interner
Scheduler), analog zu :mod:`app.send_digests`.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import ErrorReport

logger = logging.getLogger("logwatch.retention")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def cutoff_for(retention_days: int, now: Optional[datetime] = None) -> datetime:
    """Berechnet den Stichtag: alles mit ``received_at`` davor wird gelöscht."""
    ref = now or _utcnow()
    return ref - timedelta(days=int(retention_days))


def _delete_log_file(path: str) -> bool:
    """Löscht die Logdatei eines Berichts (falls vorhanden). True = gelöscht."""
    if not path:
        return False
    try:
        if os.path.isfile(path):
            os.remove(path)
            return True
    except OSError as exc:  # pragma: no cover - Dateisystemfehler sind selten
        logger.warning("Logdatei konnte nicht gelöscht werden (%s): %s", path, exc)
    return False


def purge_old_reports(db: Session, retention_days: int, *,
                      now: Optional[datetime] = None,
                      dry_run: bool = False) -> dict:
    """Löscht Fehlerberichte, die älter als ``retention_days`` Tage sind.

    Parameter
    ---------
    db:
        Offene SQLAlchemy-Session.
    retention_days:
        Aufbewahrungsfrist in Tagen. **<= 0 deaktiviert** die Löschung komplett
        (es wird nichts entfernt) – wichtig für die Abwärtskompatibilität.
    now:
        Referenzzeitpunkt (für Tests injizierbar); Standard: aktuelle UTC-Zeit.
    dry_run:
        Wenn ``True``, wird nur ermittelt/gezählt, aber nichts gelöscht.

    Rückgabe
    --------
    dict mit ``enabled``, ``retention_days``, ``cutoff`` (ISO oder None),
    ``reports_deleted``, ``logfiles_deleted``, ``dry_run``.
    """
    if retention_days is None or int(retention_days) <= 0:
        # Deaktiviert → bestehendes Verhalten: nichts löschen.
        return {
            "enabled": False,
            "retention_days": int(retention_days or 0),
            "cutoff": None,
            "reports_deleted": 0,
            "logfiles_deleted": 0,
            "dry_run": dry_run,
        }

    cutoff = cutoff_for(retention_days, now)
    stmt = select(ErrorReport).where(ErrorReport.received_at < cutoff)
    reports = db.execute(stmt).scalars().all()

    logfiles_deleted = 0
    reports_deleted = 0
    for report in reports:
        reports_deleted += 1
        if dry_run:
            # Im Probelauf wird nur gezählt (keine Datei entfernt, kein DB-Delete).
            if report.log_path and os.path.isfile(report.log_path):
                logfiles_deleted += 1
            continue
        if _delete_log_file(report.log_path):
            logfiles_deleted += 1
        db.delete(report)  # Kommentare werden per ORM-Cascade mitgelöscht.

    if not dry_run and reports_deleted:
        db.commit()

    return {
        "enabled": True,
        "retention_days": int(retention_days),
        "cutoff": cutoff.isoformat(),
        "reports_deleted": reports_deleted,
        "logfiles_deleted": logfiles_deleted,
        "dry_run": dry_run,
    }
