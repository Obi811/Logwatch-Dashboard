"""Dialekt-/Portabilitäts-Tests für die datenbank-agnostische Hauptversion.

Stellt sicher, dass die Model-/SQL-Änderungen weiterhin auf PostgreSQL laufen
UND zusätzlich für MySQL/MariaDB (cPanel/Host Europe) sowie SQLite (Tests)
korrektes DDL/SQL erzeugen. Es wird KEINE echte DB-Verbindung aufgebaut – nur
das Kompilieren der Statements gegen die jeweiligen Dialekte wird geprüft.

Wie die übrigen Test-Dateien wird die Umgebung VOR dem Import der App gesetzt.
"""
from __future__ import annotations

import os
import tempfile

# --- Isolierte Testumgebung einrichten, bevor die App importiert wird ---
_TMP = tempfile.mkdtemp(prefix="logwatch_dialect_test_")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{os.path.join(_TMP, 'test.db')}")
os.environ.setdefault("UPLOAD_TOKEN", "test-upload-token")
os.environ.setdefault("ADMIN_USER", "admin")
os.environ.setdefault("ADMIN_PASSWORD", "test-admin-pw")
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("UPLOAD_DIR", os.path.join(_TMP, "uploads"))
os.environ.setdefault("UPDATE_CHECK_ENABLED", "0")

import pytest  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.dialects import mysql, postgresql, sqlite  # noqa: E402
from sqlalchemy.schema import CreateTable  # noqa: E402

from app.db import Base  # noqa: E402
import app.models  # noqa: E402,F401  (sorgt für Tabellen-Registrierung)
from app.models import ErrorCode, Machine  # noqa: E402
from app.settings import Settings  # noqa: E402

_DIALECTS = {
    "postgresql": postgresql.dialect(),
    "mysql": mysql.dialect(),
    "sqlite": sqlite.dialect(),
}


@pytest.mark.parametrize("dialect_name", list(_DIALECTS))
def test_create_all_tables_compile(dialect_name):
    """Alle Tabellen erzeugen auf jedem Dialekt gültiges CREATE-TABLE-DDL."""
    dialect = _DIALECTS[dialect_name]
    assert Base.metadata.sorted_tables, "Es sollten Tabellen registriert sein."
    for table in Base.metadata.sorted_tables:
        ddl = str(CreateTable(table).compile(dialect=dialect))
        assert "CREATE TABLE" in ddl


def test_mysql_boolean_defaults_not_quoted():
    """Auf MySQL dürfen Boolean-Defaults NICHT als String 'true'/'false' rendern.

    `DEFAULT 'true'` würde MariaDB als Integer 0 interpretieren. Erwartet wird
    `DEFAULT true` / `DEFAULT false`.
    """
    ddl = str(CreateTable(ErrorCode.__table__).compile(dialect=_DIALECTS["mysql"]))
    assert "DEFAULT 'true'" not in ddl
    assert "DEFAULT 'false'" not in ddl
    assert "DEFAULT true" in ddl
    assert "DEFAULT false" in ddl


def test_ilike_is_portable_to_mysql():
    """`.ilike()` erzeugt auf MySQL `lower(...) LIKE lower(...)` (kein ILIKE)."""
    stmt = select(Machine).where(Machine.company.ilike("%x%"))
    sql = str(stmt.compile(dialect=_DIALECTS["mysql"]))
    assert "ILIKE" not in sql.upper().replace("LOWER", "")
    assert "lower(machines.company) LIKE lower" in sql


def _settings_for(url: str) -> Settings:
    old = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    try:
        return Settings()
    finally:
        if old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = old


def test_sqlalchemy_url_normalisation():
    """DATABASE_URL wird je nach Backend korrekt auf den Treiber normalisiert."""
    # PostgreSQL -> psycopg (VM-Installation, unverändert).
    assert _settings_for("postgresql://u:p@h:5432/db").sqlalchemy_url \
        == "postgresql+psycopg://u:p@h:5432/db"
    assert _settings_for("postgres://u:p@h:5432/db").sqlalchemy_url \
        == "postgresql+psycopg://u:p@h:5432/db"
    # MySQL -> pymysql + charset=utf8mb4 (cPanel/Host Europe).
    mysql_url = _settings_for("mysql://u:p@localhost:3306/db").sqlalchemy_url
    assert mysql_url.startswith("mysql+pymysql://u:p@localhost:3306/db")
    assert "charset=utf8mb4" in mysql_url
    # Bereits vollständige URLs / SQLite bleiben unverändert (bis auf charset).
    assert _settings_for("sqlite:///x.db").sqlalchemy_url == "sqlite:///x.db"


def test_passenger_wsgi_exposes_application():
    """Der Passenger-Einstiegspunkt stellt ein aufrufbares WSGI-`application` bereit."""
    import passenger_wsgi
    assert hasattr(passenger_wsgi, "application")
    assert callable(passenger_wsgi.application)
