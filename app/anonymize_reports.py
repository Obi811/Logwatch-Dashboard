"""Anonymisiert/pseudonymisiert bereits gespeicherte Fehlerberichte (DSGVO).

Als Modul aufrufbar::

    python -m app.anonymize_reports [--dry-run] [--pseudonymize-hardware]
                                    [--no-lines] [--no-hostname]

Bereinigt die Fehlerzeilen bestehender Berichte (Windows-Benutzernamen/Pfade,
IP-Adressen, E-Mails) und pseudonymisiert Hostnamen. Mit ``--pseudonymize-hardware``
werden zusätzlich Hardware-/TeamViewer-IDs pseudonymisiert. ``--dry-run`` zeigt
nur an, was geändert würde.

Als Salz wird der ``SECRET_KEY`` verwendet, damit Pseudonyme stabil, aber ohne
Kenntnis des Schlüssels nicht rückführbar sind.
"""
from __future__ import annotations

import argparse
import logging
from typing import Optional

from .anonymize import anonymize_stored_reports
from .db import SessionLocal
from .settings import get_settings


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Anonymisiert gespeicherte Fehlerberichte (DSGVO-Datenminimierung).")
    parser.add_argument("--dry-run", action="store_true",
                        help="Nur anzeigen, nichts ändern.")
    parser.add_argument("--no-lines", action="store_true",
                        help="Fehlerzeilen NICHT bereinigen.")
    parser.add_argument("--no-hostname", action="store_true",
                        help="Hostnamen NICHT pseudonymisieren.")
    parser.add_argument("--pseudonymize-hardware", action="store_true",
                        help="Zusätzlich Hardware-/TeamViewer-IDs pseudonymisieren.")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    settings = get_settings()
    db = SessionLocal()
    try:
        result = anonymize_stored_reports(
            db,
            salt=settings.secret_key,
            dry_run=args.dry_run,
            anonymize_lines=not args.no_lines,
            pseudonymize_hostname=not args.no_hostname,
            pseudonymize_hardware=args.pseudonymize_hardware,
        )
    finally:
        db.close()

    verb = "würden geändert" if result["dry_run"] else "geändert"
    print(f"Fehlerberichte gesamt: {result['reports_total']}")
    print(f"  Berichte {verb}: {result['reports_changed']}")
    print(f"  Fingerprints {verb}: {result['fingerprints_changed']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
