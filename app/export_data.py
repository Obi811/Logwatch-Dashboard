"""Datenexport für Betroffenenauskunft / Datenportabilität (DSGVO Art. 15/20).

Stellt alle zu einem Kunden bzw. einer Maschine gespeicherten Daten strukturiert
zusammen – als Python-``dict`` (JSON-serialisierbar) und als CSV (Berichtsliste).

Bewusst **nicht** exportiert werden rein interne Sicherheitsdaten wie
Passwort-Hashes der Login-Konten – ausgegeben werden nur Benutzername, Rolle und
Anlagedatum eines eventuell verknüpften Kunden-Logins.
"""
from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Customer, ErrorReport, Machine, User


def _iso(value: Optional[datetime]) -> Optional[str]:
    """Datum/Zeit → ISO-String (oder None)."""
    if value is None:
        return None
    return value.isoformat()


def _fingerprint_dict(fp) -> dict:
    return {
        "hardware_id": fp.hardware_id,
        "teamviewer_id": fp.teamviewer_id,
        "hostname": fp.hostname,
        "first_seen": _iso(fp.first_seen),
        "last_seen": _iso(fp.last_seen),
    }


def _comment_dict(comment) -> dict:
    return {
        "author": comment.author.username if comment.author else None,
        "body": comment.body,
        "created_at": _iso(comment.created_at),
    }


def _report_dict(report: ErrorReport) -> dict:
    return {
        "id": report.id,
        "machine_id": report.machine_id,
        "hardware_id": report.hardware_id,
        "teamviewer_id": report.teamviewer_id,
        "hostname": report.hostname,
        "timestamp": _iso(report.timestamp),
        "received_at": _iso(report.received_at),
        "error_count": report.error_count,
        "error_lines": report.error_lines,
        "log_filename": report.log_filename,
        "status": report.status,
        "closed_at": _iso(report.closed_at),
        "closed_by": report.closed_by,
        "note": report.note,
        "comments": [_comment_dict(c) for c in report.comments],
    }


def _machine_dict(machine: Machine) -> dict:
    return {
        "machine_id": machine.machine_id,
        "company": machine.company,
        "first_seen": _iso(machine.first_seen),
        "last_seen": _iso(machine.last_seen),
        "notes": machine.notes,
        "customer_id": machine.customer_id,
        "copy_warning_ack_at": _iso(machine.copy_warning_ack_at),
        "copy_warning_ack_by": machine.copy_warning_ack_by,
        "fingerprints": [_fingerprint_dict(f) for f in machine.fingerprints],
        "reports": [_report_dict(r) for r in machine.reports],
    }


def export_customer(db: Session, customer_id: int) -> Optional[dict]:
    """Baut die vollständige Datenauskunft zu einem Kunden auf.

    Rückgabe ``None``, wenn der Kunde nicht existiert.
    """
    customer = db.get(Customer, customer_id)
    if customer is None:
        return None

    machines = db.execute(
        select(Machine).where(Machine.customer_id == customer_id)
        .order_by(Machine.machine_id)
    ).scalars().all()

    logins = db.execute(
        select(User).where(User.customer_id == customer_id).order_by(User.username)
    ).scalars().all()

    return {
        "export_type": "customer",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "customer": {
            "id": customer.id,
            "name": customer.name,
            "email": customer.email,
            "contact": customer.contact,
            "note": customer.note,
            "notify_on_error": customer.notify_on_error,
            "digest_interval": customer.digest_interval,
            "last_digest_sent_at": _iso(customer.last_digest_sent_at),
            "created_at": _iso(customer.created_at),
        },
        "logins": [
            {"username": u.username, "role": u.role, "created_at": _iso(u.created_at)}
            for u in logins
        ],
        "machines": [_machine_dict(m) for m in machines],
    }


def export_machine(db: Session, machine_id: str) -> Optional[dict]:
    """Baut die vollständige Datenauskunft zu einer Maschine auf.

    Rückgabe ``None``, wenn die Maschine nicht existiert.
    """
    machine = db.get(Machine, machine_id)
    if machine is None:
        return None
    return {
        "export_type": "machine",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "machine": _machine_dict(machine),
    }


def to_json(data: dict) -> str:
    """Serialisiert die Exportstruktur als lesbares JSON (UTF-8)."""
    return json.dumps(data, ensure_ascii=False, indent=2)


def reports_to_csv(data: dict) -> str:
    """Flache CSV-Liste aller Fehlerberichte aus einer Exportstruktur.

    Akzeptiert sowohl eine Kunden- als auch eine Maschinen-Exportstruktur.
    """
    if data.get("export_type") == "machine":
        machines = [data["machine"]]
    else:
        machines = data.get("machines", [])

    fieldnames = [
        "machine_id", "company", "report_id", "hostname", "hardware_id",
        "teamviewer_id", "timestamp", "received_at", "error_count", "status",
        "closed_at", "closed_by", "comment_count",
    ]
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for machine in machines:
        for report in machine.get("reports", []):
            writer.writerow({
                "machine_id": machine.get("machine_id"),
                "company": machine.get("company"),
                "report_id": report.get("id"),
                "hostname": report.get("hostname"),
                "hardware_id": report.get("hardware_id"),
                "teamviewer_id": report.get("teamviewer_id"),
                "timestamp": report.get("timestamp"),
                "received_at": report.get("received_at"),
                "error_count": report.get("error_count"),
                "status": report.get("status"),
                "closed_at": report.get("closed_at"),
                "closed_by": report.get("closed_by"),
                "comment_count": len(report.get("comments", [])),
            })
    return buf.getvalue()
