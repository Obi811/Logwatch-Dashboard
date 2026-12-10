"""Passenger-Einstiegspunkt für cPanel / Shared Hosting (Host Europe).

Phusion Passenger ("Setup Python App" in cPanel) erwartet eine WSGI-Anwendung
namens ``application`` in dieser Datei im Anwendungswurzelverzeichnis.

Das Dashboard ist eine ASGI-App (FastAPI/Starlette). Mit ``a2wsgi`` wird sie
ohne jede Code-Änderung als WSGI bereitgestellt – derselbe Anwendungscode läuft
also unverändert sowohl per uvicorn/ASGI (VM) als auch per Passenger/WSGI (cPanel).

Die ``.env`` wird von ``app.settings`` über einen absoluten Pfad geladen, daher
funktioniert die Konfiguration auch dann, wenn Passenger das Arbeitsverzeichnis
ändert. Zur Sicherheit wird das Projektverzeichnis zusätzlich in ``sys.path``
aufgenommen, damit ``import app`` zuverlässig gelingt.
"""
from __future__ import annotations

import os
import sys

# Projektwurzel (Verzeichnis dieser Datei) sicher in den Importpfad aufnehmen,
# unabhängig vom aktuellen Arbeitsverzeichnis, das Passenger setzt.
_PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from a2wsgi import ASGIMiddleware  # noqa: E402
from app.main import app as _asgi_app  # noqa: E402

# WSGI-Callable, das Passenger aufruft.
application = ASGIMiddleware(_asgi_app)
