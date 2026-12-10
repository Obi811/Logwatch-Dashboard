"""Vollständige (harte) Löschung eines Kunden inkl. aller zugehörigen Daten.

Die Standard-Kundenlöschung im Dashboard entkoppelt Maschinen und Kunden-Logins
nur (FK ``ON DELETE SET NULL``) – die Fehlerberichte bleiben als „interne"
Maschinen erhalten. Für das DSGVO-Löschkonzept (Art. 17, „Recht auf Löschung")
gibt es zusätzlich diese **harte** Löschung: Sie entfernt den Kunden **samt**
seinen Maschinen und deren Fehlerberichten, Kommentaren, Hardware-Fingerprints
und den Logdateien auf der Platte.

Die Kunden-Login-Konten (Rolle ``kunde``) werden wie bisher nur entkoppelt
(``customer_id = NULL``), nicht gelöscht – sie sind eigenständige Benutzerkonten
und können separat über die Benutzerverwaltung entfernt werden.
"""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Customer, Machine, User
from .retention import _delete_log_file

logger = logging.getLogger("logwatch.deletion")


def hard_delete_customer(db: Session, customer: Customer, *,
                         delete_logfiles: bool = True) -> dict:
    """Löscht einen Kunden vollständig inkl. Maschinen, Berichten und Logdateien.

    Parameter
    ---------
    db:
        Offene SQLAlchemy-Session.
    customer:
        Der zu löschende Kunde (ORM-Objekt).
    delete_logfiles:
        Wenn ``True`` (Standard), werden die Logdateien der Berichte auf der
        Platte mitgelöscht.

    Rückgabe
    --------
    dict mit ``customer_id``, ``machines_deleted``, ``reports_deleted``,
    ``logfiles_deleted``, ``users_detached``.

    Der eigentliche Commit erfolgt durch den Aufrufer **nicht** – diese Funktion
    committet selbst, damit sie auch als Skript nutzbar ist.
    """
    customer_id = customer.id

    machines = db.execute(
        select(Machine).where(Machine.customer_id == customer_id)
    ).scalars().all()

    machines_deleted = 0
    reports_deleted = 0
    logfiles_deleted = 0

    for machine in machines:
        # Berichte zuerst einsammeln, um die Logdateien zu entfernen – die
        # DB-Zeilen (Berichte, Kommentare, Fingerprints) gehen anschließend per
        # ORM-Cascade mit der Maschine mit.
        for report in list(machine.reports):
            reports_deleted += 1
            if delete_logfiles and _delete_log_file(report.log_path):
                logfiles_deleted += 1
        db.delete(machine)
        machines_deleted += 1

    # Kunden-Login-Konten nur entkoppeln (nicht löschen).
    users = db.execute(
        select(User).where(User.customer_id == customer_id)
    ).scalars().all()
    users_detached = 0
    for user in users:
        user.customer_id = None
        users_detached += 1

    db.delete(customer)
    db.commit()

    result = {
        "customer_id": customer_id,
        "machines_deleted": machines_deleted,
        "reports_deleted": reports_deleted,
        "logfiles_deleted": logfiles_deleted,
        "users_detached": users_detached,
    }
    logger.info("Kunde %s hart gelöscht: %s", customer_id, result)
    return result
