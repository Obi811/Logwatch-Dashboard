"""Zentrale Einstellungen des Dashboards (aus Umgebungsvariablen/.env)."""
from __future__ import annotations

import os
from functools import lru_cache

from dotenv import load_dotenv

# .env aus dem Projektwurzelverzeichnis laden (falls vorhanden).
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(_PROJECT_ROOT, ".env"))


class Settings:
    def __init__(self) -> None:
        self.project_root = _PROJECT_ROOT
        self.database_url = os.environ.get("DATABASE_URL", "")
        self.admin_user = os.environ.get("ADMIN_USER", "admin")
        self.admin_password = os.environ.get("ADMIN_PASSWORD", "")
        self.upload_token = os.environ.get("UPLOAD_TOKEN", "")
        self.secret_key = os.environ.get("SECRET_KEY", "dev-insecure-secret-change-me")
        self.public_host = os.environ.get("PUBLIC_HOST", "")
        # Erlaubte Host-Header (Schutz gegen Host-Header-Spoofing) über
        # TrustedHostMiddleware. Komma-separiert, Default "*" = jeder Host
        # (bestehendes Verhalten, bricht die VM-Installation nicht). Für den
        # Produktivbetrieb eng setzen, z.B.:
        #   ALLOWED_HOSTS=logwatch.obitron.de,www.logwatch.obitron.de
        raw_hosts = os.environ.get("ALLOWED_HOSTS", "*").strip()
        self.allowed_hosts = (
            ["*"] if raw_hosts in ("", "*")
            else [h.strip() for h in raw_hosts.split(",") if h.strip()]
        )
        # Session-Cookie nur über HTTPS senden (empfohlen hinter HTTPS/Proxy).
        # Default aus: lokaler/HTTP-Zugriff (z.B. VM-Healthcheck) bleibt möglich.
        # Auf cPanel/Produktiv hinter HTTPS: SESSION_COOKIE_SECURE=1 setzen.
        self.session_cookie_secure = (
            os.environ.get("SESSION_COOKIE_SECURE", "0").strip().lower()
            in ("1", "true", "yes", "on")
        )
        # SameSite-Attribut für das Session-Cookie (CSRF-Abschwächung).
        # Erlaubt: "lax" (Standard), "strict", "none". Ungültige Werte -> "lax".
        samesite = os.environ.get("SESSION_COOKIE_SAMESITE", "lax").strip().lower()
        if samesite not in ("lax", "strict", "none"):
            samesite = "lax"
        self.session_cookie_samesite = samesite

        # Login-Härtung: Brute-Force-/Rate-Limit-Schutz. LOGIN_MAX_ATTEMPTS = 0
        # deaktiviert die Sperre (bisheriges Verhalten). Standard: 5 Fehlversuche,
        # danach 300 s Sperre – je Kombination aus IP und Benutzername.
        try:
            self.login_max_attempts = int(
                os.environ.get("LOGIN_MAX_ATTEMPTS", "5") or "5")
        except (ValueError, TypeError):
            self.login_max_attempts = 5
        if self.login_max_attempts < 0:
            self.login_max_attempts = 0
        try:
            self.login_lockout_seconds = int(
                os.environ.get("LOGIN_LOCKOUT_SECONDS", "300") or "300")
        except (ValueError, TypeError):
            self.login_lockout_seconds = 300
        if self.login_lockout_seconds < 0:
            self.login_lockout_seconds = 0
        # Optionales einfaches Login-Audit-Log (Dateipfad). Leer = aus.
        self.login_audit_log = os.environ.get("LOGIN_AUDIT_LOG", "").strip()
        # Erlaubte CORS-Origins für die App-/REST-API (komma-separiert).
        # Default "*" erlaubt am Anfang jeden Ursprung; später eng setzen
        # (z.B. "https://app.example.com,https://admin.example.com").
        raw_origins = os.environ.get("API_CORS_ORIGINS", "*").strip()
        self.api_cors_origins = (
            ["*"] if raw_origins in ("", "*")
            else [o.strip() for o in raw_origins.split(",") if o.strip()]
        )
        # Optionales GitHub-Token für die Update-Prüfung (nötig nur bei privatem Repo).
        self.github_pat = os.environ.get("GITHUB_PAT", "").strip()
        # Update-Hinweis (Variante 1) – standardmäßig aktiv; in Tests/Offline abschaltbar.
        self.update_check_enabled = (
            os.environ.get("UPDATE_CHECK_ENABLED", "1").strip().lower()
            not in ("0", "false", "no", "off", "")
        )
        # SMTP-Fallback aus der Umgebung. Die primäre Quelle ist die DB-Tabelle
        # `smtp_settings` (über die Admin-UI pflegbar); ist dort nichts hinterlegt,
        # greift diese Env-Konfiguration. Das Passwort steht hier IM KLARTEXT in der
        # .env (Datei-Rechte beachten) – in der DB wird es verschlüsselt abgelegt.
        self.smtp_host = os.environ.get("SMTP_HOST", "").strip()
        try:
            self.smtp_port = int(os.environ.get("SMTP_PORT", "587") or "587")
        except (ValueError, TypeError):
            self.smtp_port = 587
        self.smtp_user = os.environ.get("SMTP_USER", "").strip()
        self.smtp_password = os.environ.get("SMTP_PASSWORD", "")
        self.smtp_from_email = os.environ.get("SMTP_FROM_EMAIL", "").strip()
        self.smtp_from_name = os.environ.get("SMTP_FROM_NAME", "LogWatch Dashboard").strip()
        # Transportverschlüsselung: "starttls" | "ssl" | "none".
        sec = os.environ.get("SMTP_SECURITY", "starttls").strip().lower()
        self.smtp_security = sec if sec in ("starttls", "ssl", "none") else "starttls"

        # Aufbewahrungsdauer für Fehlerberichte in Tagen (DSGVO-Löschkonzept).
        # 0 (Standard) = unbegrenzt / Funktion deaktiviert → bestehendes Verhalten
        # bleibt unverändert. Werte > 0 aktivieren die automatische Löschung von
        # Fehlerberichten (und deren Logdateien), die älter als die Frist sind.
        try:
            self.error_report_retention_days = int(
                os.environ.get("ERROR_REPORT_RETENTION_DAYS", "0") or "0")
        except (ValueError, TypeError):
            self.error_report_retention_days = 0
        if self.error_report_retention_days < 0:
            self.error_report_retention_days = 0

        # DSGVO – Datenminimierung beim Logimport (Art. 5). Standard aus: das
        # bisherige Verhalten (Rohdaten werden gespeichert) bleibt unverändert.
        # Aktiviert (ANONYMIZE_ON_IMPORT=1), werden beim Import die Fehlerzeilen
        # (Windows-Benutzernamen/Pfade, IP-Adressen, E-Mails) bereinigt und der
        # Hostname pseudonymisiert, bevor sie gespeichert werden.
        self.anonymize_on_import = (
            os.environ.get("ANONYMIZE_ON_IMPORT", "0").strip().lower()
            in ("1", "true", "yes", "on")
        )

        upload_dir = os.environ.get("UPLOAD_DIR", os.path.join(_PROJECT_ROOT, "data", "uploads"))
        if not os.path.isabs(upload_dir):
            upload_dir = os.path.join(_PROJECT_ROOT, upload_dir)
        self.upload_dir = upload_dir
        os.makedirs(self.upload_dir, exist_ok=True)

    @property
    def sqlalchemy_url(self) -> str:
        """Normalisiert die DATABASE_URL auf den passenden SQLAlchemy-Treiber.

        - PostgreSQL (VM): ``postgresql://`` / ``postgres://`` -> ``postgresql+psycopg://``.
        - MySQL/MariaDB (cPanel): ``mysql://`` -> ``mysql+pymysql://``; fehlt ein
          ``charset``, wird automatisch ``charset=utf8mb4`` ergänzt (volle
          Unicode-Unterstützung inkl. Emoji/4-Byte-Zeichen).
        - Alles andere (z.B. ``sqlite://`` in Tests oder bereits mit ``+treiber``
          angegebene URLs) wird unverändert durchgereicht.
        """
        url = self.database_url
        if url.startswith("postgresql://"):
            return "postgresql+psycopg://" + url[len("postgresql://"):]
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://"):]
        if url.startswith("mysql://"):
            url = "mysql+pymysql://" + url[len("mysql://"):]
        if url.startswith("mysql+pymysql://") and "charset=" not in url:
            url += ("&" if "?" in url else "?") + "charset=utf8mb4"
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
