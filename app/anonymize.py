"""Anonymisierung / Pseudonymisierung identifizierender Daten (DSGVO Art. 5).

Dieses Modul stellt reine, gut testbare Funktionen bereit, um personenbezogene
bzw. identifizierende Angaben in Fehlerberichten/Logs zu entschärfen:

* **Anonymisieren** (``anonymize_text``): ersetzt Werte unwiederbringlich durch
  Platzhalter – Windows-Benutzernamen in Pfaden, IP-Adressen, E-Mail-Adressen.
* **Pseudonymisieren** (``pseudonymize``): ersetzt einen Wert durch ein
  deterministisches, gesalzenes Kürzel. Gleiche Eingaben ergeben dasselbe Kürzel
  (Korrelation bleibt möglich), ohne den Klartext preiszugeben.

Die Funktionen sind bewusst **konfigurierbar** (einzelne Kategorien lassen sich
ab-/zuschalten) und haben keine Seiteneffekte auf die Datenbank. Höhere
Operationen (Import-Hook, Bulk-Lauf) bauen darauf auf.
"""
from __future__ import annotations

import hashlib
import re
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import ErrorReport, HardwareFingerprint

# Platzhalter
_USER_PLACEHOLDER = "<anonymisiert>"
_IP_PLACEHOLDER = "<ip-anonymisiert>"
_MAIL_PLACEHOLDER = "<mail-anonymisiert>"

# Windows-Benutzerpfade: C:\Users\<name>\...  bzw.  C:\Dokumente und Einstellungen\<name>
_WIN_USER_RE = re.compile(
    r"(?P<prefix>[A-Za-z]:\\(?:Users|Dokumente und Einstellungen|Benutzer)\\)"
    r"(?P<user>[^\\\/\r\n\"'<>|]+)",
    re.IGNORECASE,
)
# Unix-Home-Pfade: /home/<name>/...  oder  /Users/<name>/...
_UNIX_USER_RE = re.compile(
    r"(?P<prefix>/(?:home|Users)/)(?P<user>[^/\r\n\"'<>|]+)")

# IPv4-Adressen
_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
# IPv6-Adressen (grob; deckt übliche Schreibweisen ab)
_IPV6_RE = re.compile(r"\b(?:[0-9A-Fa-f]{1,4}:){2,7}[0-9A-Fa-f]{1,4}\b")
# E-Mail-Adressen
_MAIL_RE = re.compile(r"\b[\w.%+\-]+@[\w.\-]+\.[A-Za-z]{2,}\b")


def anonymize_text(text: Optional[str], *,
                   usernames: bool = True,
                   ips: bool = True,
                   emails: bool = True) -> str:
    """Bereinigt Freitext (z.B. Fehlerzeilen) von identifizierenden Angaben.

    Parameter schalten die einzelnen Kategorien zu/ab. Rückgabe ist immer ein
    String (``None`` → ``""``).
    """
    if not text:
        return ""
    result = text
    if usernames:
        result = _WIN_USER_RE.sub(
            lambda m: m.group("prefix") + _USER_PLACEHOLDER, result)
        result = _UNIX_USER_RE.sub(
            lambda m: m.group("prefix") + _USER_PLACEHOLDER, result)
    if emails:
        # E-Mails vor IPs ersetzen (eine Mail kann Ziffern/Punkte enthalten).
        result = _MAIL_RE.sub(_MAIL_PLACEHOLDER, result)
    if ips:
        result = _IPV6_RE.sub(_IP_PLACEHOLDER, result)
        result = _IPV4_RE.sub(_IP_PLACEHOLDER, result)
    return result


def pseudonymize(value: Optional[str], *, salt: str = "",
                 prefix: str = "anon", length: int = 10) -> str:
    """Deterministisches, gesalzenes Pseudonym für einen Wert.

    Gleiche ``value``/``salt`` ergeben dasselbe Kürzel. Leere Werte bleiben leer.
    """
    if not value:
        return ""
    digest = hashlib.sha256(f"{salt}:{value}".encode("utf-8")).hexdigest()
    return f"{prefix}-{digest[:max(4, int(length))]}"


def anonymize_report_fields(*, hostname: str = "", error_lines: str = "",
                            hardware_id: str = "", teamviewer_id: str = "",
                            salt: str = "",
                            anonymize_lines: bool = True,
                            pseudonymize_hostname: bool = True,
                            pseudonymize_hardware: bool = False) -> dict:
    """Liefert anonymisierte/pseudonymisierte Felder für einen Fehlerbericht.

    Gibt ein ``dict`` mit den (ggf. veränderten) Feldern zurück. Welche Felder
    behandelt werden, ist über die Schalter konfigurierbar. Felder, die nicht
    behandelt werden, bleiben unverändert.
    """
    out = {
        "hostname": hostname,
        "error_lines": error_lines,
        "hardware_id": hardware_id,
        "teamviewer_id": teamviewer_id,
    }
    if anonymize_lines:
        out["error_lines"] = anonymize_text(error_lines)
    if pseudonymize_hostname and hostname:
        out["hostname"] = pseudonymize(hostname, salt=salt, prefix="host")
    if pseudonymize_hardware:
        if hardware_id:
            out["hardware_id"] = pseudonymize(hardware_id, salt=salt, prefix="hw")
        if teamviewer_id:
            out["teamviewer_id"] = pseudonymize(teamviewer_id, salt=salt, prefix="tv")
    return out


def anonymize_stored_reports(db: Session, *, salt: str = "",
                             dry_run: bool = False,
                             anonymize_lines: bool = True,
                             pseudonymize_hostname: bool = True,
                             pseudonymize_hardware: bool = False) -> dict:
    """Anonymisiert/pseudonymisiert bereits gespeicherte Fehlerberichte in der DB.

    Läuft über alle ``error_reports`` (und – bei ``pseudonymize_hostname`` – über
    die ``hardware_fingerprints``) und wendet :func:`anonymize_report_fields` an.
    ``dry_run`` zählt nur, ohne zu schreiben.

    Rückgabe: dict mit ``reports_total``, ``reports_changed``,
    ``fingerprints_changed``, ``dry_run``.
    """
    reports = db.execute(select(ErrorReport)).scalars().all()
    reports_changed = 0
    for report in reports:
        fields = anonymize_report_fields(
            hostname=report.hostname or "",
            error_lines=report.error_lines or "",
            hardware_id=report.hardware_id or "",
            teamviewer_id=report.teamviewer_id or "",
            salt=salt,
            anonymize_lines=anonymize_lines,
            pseudonymize_hostname=pseudonymize_hostname,
            pseudonymize_hardware=pseudonymize_hardware,
        )
        changed = (
            fields["hostname"] != (report.hostname or "")
            or fields["error_lines"] != (report.error_lines or "")
            or fields["hardware_id"] != (report.hardware_id or "")
            or fields["teamviewer_id"] != (report.teamviewer_id or "")
        )
        if changed:
            reports_changed += 1
            if not dry_run:
                report.hostname = fields["hostname"]
                report.error_lines = fields["error_lines"]
                report.hardware_id = fields["hardware_id"]
                report.teamviewer_id = fields["teamviewer_id"]

    fingerprints_changed = 0
    if pseudonymize_hostname or pseudonymize_hardware:
        fps = db.execute(select(HardwareFingerprint)).scalars().all()
        for fp in fps:
            new_host = (pseudonymize(fp.hostname, salt=salt, prefix="host")
                        if (pseudonymize_hostname and fp.hostname) else fp.hostname)
            new_hw = (pseudonymize(fp.hardware_id, salt=salt, prefix="hw")
                      if (pseudonymize_hardware and fp.hardware_id) else fp.hardware_id)
            new_tv = (pseudonymize(fp.teamviewer_id, salt=salt, prefix="tv")
                      if (pseudonymize_hardware and fp.teamviewer_id) else fp.teamviewer_id)
            if new_host != fp.hostname or new_hw != fp.hardware_id or new_tv != fp.teamviewer_id:
                fingerprints_changed += 1
                if not dry_run:
                    fp.hostname = new_host
                    fp.hardware_id = new_hw
                    fp.teamviewer_id = new_tv

    if not dry_run and (reports_changed or fingerprints_changed):
        db.commit()

    return {
        "reports_total": len(reports),
        "reports_changed": reports_changed,
        "fingerprints_changed": fingerprints_changed,
        "dry_run": dry_run,
    }
