#!/usr/bin/env bash
#
# LogWatch Dashboard – Cron-Wrapper für den E-Mail-Sammelversand (Digest) auf cPanel
# ---------------------------------------------------------------------------------
# Führt `python -m app.send_digests` in der von cPanel angelegten virtuellen
# Python-Umgebung aus und schreibt die Ausgabe in eine Logdatei im App-Verzeichnis.
#
# Einrichtung in cPanel -> "Cron Jobs", z.B. täglich um 06:00 Uhr:
#   0 6 * * *  /home/DEINUSER/logwatch.obitron.de/deploy/cpanel/run_digests.sh
#
# Den Python-Interpreter der virtuellen Umgebung entweder
#   a) in der .env als VENV_PYTHON=... hinterlegen (empfohlen), oder
#   b) hier unten als Fallback-Pfad direkt eintragen, oder
#   c) im Cron-Befehl als Umgebungsvariable voranstellen:
#        VENV_PYTHON=/home/.../bin/python /home/.../run_digests.sh
#
# Der Versand ist idempotent (steuert sich über last_digest_sent_at), ein
# doppelter Lauf schadet also nicht.

set -euo pipefail

# App-Wurzelverzeichnis = eine Ebene über deploy/cpanel/ (CWD-unabhängig).
APP_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${APP_ROOT}"

# .env laden (für VENV_PYTHON und – falls nötig – weitere Variablen), ohne
# Kommentare/Leerzeilen zu exportieren.
if [ -f "${APP_ROOT}/.env" ]; then
  set -a
  # shellcheck disable=SC1090,SC1091
  . <(grep -E '^[A-Za-z_][A-Za-z0-9_]*=' "${APP_ROOT}/.env")
  set +a
fi

# Python der virtuellen Umgebung bestimmen:
#   1) Umgebungsvariable/`.env`-Wert VENV_PYTHON, sonst
#   2) Fallback-Pfad hier (bitte anpassen), sonst
#   3) python3 aus dem PATH.
FALLBACK_VENV_PYTHON=""   # z.B. /home/DEINUSER/virtualenv/logwatch.obitron.de/3.11/bin/python
PYTHON_BIN="${VENV_PYTHON:-${FALLBACK_VENV_PYTHON}}"
if [ -z "${PYTHON_BIN}" ]; then
  PYTHON_BIN="$(command -v python3 || true)"
fi

if [ -z "${PYTHON_BIN}" ] || [ ! -x "${PYTHON_BIN}" ]; then
  echo "FEHLER: Kein Python-Interpreter gefunden. VENV_PYTHON in der .env setzen" >&2
  echo "        oder FALLBACK_VENV_PYTHON in diesem Skript eintragen." >&2
  exit 2
fi

LOG_DIR="${APP_ROOT}/data"
mkdir -p "${LOG_DIR}"
LOG_FILE="${LOG_DIR}/digests.log"

echo "===== $(date '+%Y-%m-%d %H:%M:%S') – Digest-Lauf startet (${PYTHON_BIN}) =====" >> "${LOG_FILE}"
set +e
"${PYTHON_BIN}" -m app.send_digests >> "${LOG_FILE}" 2>&1
RC=$?
set -e
echo "===== $(date '+%Y-%m-%d %H:%M:%S') – Digest-Lauf beendet (Exit ${RC}) =====" >> "${LOG_FILE}"
exit ${RC}
