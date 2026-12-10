"""Löscht abgelaufene Fehlerberichte nach der Aufbewahrungsfrist (DSGVO).

Als Modul aufrufbar::

    python -m app.purge_reports [--dry-run] [--days N]

Ohne ``--days`` wird die Frist aus ``ERROR_REPORT_RETENTION_DAYS`` verwendet
(Standard 0 = deaktiviert, es wird nichts gelöscht). Mit ``--days N`` lässt sich
die Frist für einen einzelnen Lauf überschreiben. ``--dry-run`` zeigt nur an,
was gelöscht würde.

Vorgesehen für einen externen Cronjob bzw. einen systemd-Timer (analog zu
``app.send_digests``).
"""
from __future__ import annotations

import argparse
import logging
from typing import Optional

from .db import SessionLocal
from .retention import purge_old_reports
from .settings import get_settings


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Löscht Fehlerberichte, die älter als die Aufbewahrungsfrist sind.")
    parser.add_argument("--dry-run", action="store_true",
                        help="Nur anzeigen, nichts löschen.")
    parser.add_argument("--days", type=int, default=None,
                        help="Aufbewahrungsfrist in Tagen (überschreibt "
                             "ERROR_REPORT_RETENTION_DAYS für diesen Lauf).")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    settings = get_settings()
    retention_days = args.days if args.days is not None else settings.error_report_retention_days

    db = SessionLocal()
    try:
        result = purge_old_reports(db, retention_days, dry_run=args.dry_run)
    finally:
        db.close()

    if not result["enabled"]:
        print("Aufbewahrungs-Löschung ist deaktiviert "
              "(ERROR_REPORT_RETENTION_DAYS=0 bzw. --days 0). Es wurde nichts gelöscht.")
        return 0

    verb = "würde gelöscht" if result["dry_run"] else "gelöscht"
    print(f"Aufbewahrung: {result['retention_days']} Tage "
          f"(Stichtag {result['cutoff']}).")
    print(f"  Fehlerberichte {verb}: {result['reports_deleted']}")
    print(f"  Logdateien {verb}: {result['logfiles_deleted']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
