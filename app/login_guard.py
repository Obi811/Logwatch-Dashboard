"""Login-Härtung: Rate-Limiting mit Sperrzeit und einfaches Audit-Log.

Enthält einen leichtgewichtigen, prozessinternen Brute-Force-Schutz
(:class:`LoginRateLimiter`) sowie eine Hilfsfunktion zum Protokollieren von
Login-Versuchen (:func:`audit_login`).

Der Rate-Limiter zählt fehlgeschlagene Anmeldeversuche je Schlüssel (üblicherweise
Kombination aus Client-IP und Benutzername). Nach ``max_attempts`` Fehlversuchen
wird der Schlüssel für ``lockout_seconds`` gesperrt. Ein erfolgreicher Login setzt
den Zähler zurück. ``max_attempts <= 0`` deaktiviert die Sperre vollständig
(bisheriges Verhalten).

Der Speicher ist bewusst **in-memory** (pro Prozess) gehalten – ausreichend für
einen einzelnen Dienst/Worker und ohne zusätzliche Abhängigkeiten. Für ein
Mehr-Worker-Setup müsste ein geteilter Speicher (z.B. Redis) ergänzt werden.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Callable, Optional

logger = logging.getLogger("logwatch.login")
audit_logger = logging.getLogger("logwatch.login.audit")


class LoginRateLimiter:
    """Prozessinterner Rate-Limiter mit Sperrzeit."""

    def __init__(self, max_attempts: int, lockout_seconds: int,
                 now_fn: Callable[[], float] = time.monotonic):
        self.max_attempts = int(max_attempts)
        self.lockout_seconds = int(lockout_seconds)
        self._now = now_fn
        self._lock = threading.Lock()
        # key -> {"fails": int, "locked_until": float}
        self._state: dict[str, dict] = {}

    @property
    def enabled(self) -> bool:
        return self.max_attempts > 0

    def check(self, key: str) -> tuple[bool, int]:
        """Prüft, ob ein Versuch erlaubt ist.

        Rückgabe ``(allowed, retry_after_seconds)``. Bei aktiver Sperre ist
        ``allowed=False`` und ``retry_after`` die verbleibende Sperrzeit (Sek.).
        """
        if not self.enabled:
            return True, 0
        with self._lock:
            entry = self._state.get(key)
            if not entry:
                return True, 0
            locked_until = entry.get("locked_until", 0.0)
            if locked_until > self._now():
                return False, int(locked_until - self._now()) + 1
            return True, 0

    def register_failure(self, key: str) -> None:
        """Verbucht einen Fehlversuch und aktiviert ggf. die Sperre."""
        if not self.enabled:
            return
        with self._lock:
            entry = self._state.setdefault(key, {"fails": 0, "locked_until": 0.0})
            # Abgelaufene Sperre zurücksetzen.
            if entry["locked_until"] and entry["locked_until"] <= self._now():
                entry["fails"] = 0
                entry["locked_until"] = 0.0
            entry["fails"] += 1
            if entry["fails"] >= self.max_attempts:
                entry["locked_until"] = self._now() + self.lockout_seconds

    def register_success(self, key: str) -> None:
        """Setzt den Zähler nach erfolgreichem Login zurück."""
        if not self.enabled:
            return
        with self._lock:
            self._state.pop(key, None)

    def reset(self) -> None:
        """Löscht den gesamten Zustand (v.a. für Tests)."""
        with self._lock:
            self._state.clear()


def client_key(ip: Optional[str], username: str) -> str:
    """Baut den Rate-Limit-Schlüssel aus IP und Benutzername."""
    return f"{ip or 'unknown'}|{(username or '').lower()}"


_audit_file_handler_path: Optional[str] = None


def _ensure_audit_file_handler(path: str) -> None:
    """Hängt (einmalig) einen FileHandler an das Audit-Log, falls konfiguriert."""
    global _audit_file_handler_path
    if not path or _audit_file_handler_path == path:
        return
    try:
        handler = logging.FileHandler(path, encoding="utf-8")
        handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)s %(message)s"))
        audit_logger.addHandler(handler)
        audit_logger.setLevel(logging.INFO)
        _audit_file_handler_path = path
    except OSError as exc:  # pragma: no cover - Dateisystemfehler sind selten
        logger.warning("Login-Audit-Log kann nicht geöffnet werden (%s): %s",
                       path, exc)


def audit_login(username: str, ip: Optional[str], *, success: bool,
                reason: str = "", audit_log_path: str = "") -> None:
    """Protokolliert einen Login-Versuch (Erfolg/Misserfolg).

    Schreibt immer in den Standard-Logger; bei gesetztem ``audit_log_path``
    zusätzlich in die angegebene Datei.
    """
    if audit_log_path:
        _ensure_audit_file_handler(audit_log_path)
    status = "ERFOLG" if success else "FEHLSCHLAG"
    msg = f"Login {status} user={username!r} ip={ip or 'unknown'}"
    if reason:
        msg += f" grund={reason}"
    audit_logger.info(msg)
