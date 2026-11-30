#!/usr/bin/env bash
#
# LogWatch Dashboard – idempotenter Installer/Updater
# ---------------------------------------------------
# Richtet das Dashboard auf einem Linux-Server (systemd + nginx) ein bzw.
# aktualisiert eine bestehende Installation. Das Skript ist mehrfach ausführbar,
# ohne Schaden anzurichten: es legt das venv nur an, wenn es fehlt, installiert
# Requirements erneut, führt die *idempotente* DB-Initialisierung aus (löscht
# NIE Daten) und verknüpft systemd-Units sowie den nginx-vhost.
#
# Konfiguration: entweder über die Variablen am Kopf (unten) oder per
# Umgebungsvariablen beim Aufruf, z.B.:
#   SERVER_NAME=logwatch.example.com APP_PORT=8070 sudo -E bash deploy/install.sh
#
# Hinweis: Das Skript selbst NICHT mit Root-venv anlegen – es nutzt sudo nur für
# die System-Schritte (systemd, nginx). Am einfachsten als der Service-User (z.B.
# ubuntu) mit sudo-Rechten ausführen.

set -euo pipefail

# ----------------------------------------------------------------------------
# Konfiguration (Defaults passen zur Produktiv-VM; per Env überschreibbar)
# ----------------------------------------------------------------------------
# Projektverzeichnis: Standard = Repo-Wurzel relativ zu diesem Skript.
_SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="${PROJECT_DIR:-$(cd "${_SCRIPT_DIR}/.." && pwd)}"
# Linux-Benutzer, unter dem der Dienst läuft.
SERVICE_USER="${SERVICE_USER:-ubuntu}"
# Port, auf dem uvicorn lokal lauscht (nur intern, hinter nginx).
APP_PORT="${APP_PORT:-8070}"
# nginx server_name. Auf der Abacus-VM ist das der interne Name
# "logwatch-dash.vm.internal"; auf einem eigenen Server die echte Domain,
# z.B. "logwatch.example.com".
SERVER_NAME="${SERVER_NAME:-logwatch-dash.vm.internal}"
# Host-Header, den nginx an die App weiterreicht. Auf der Abacus-VM kommt der
# echte Public-Host über "$http_x_original_host"; auf einem eigenen Server mit
# echter Domain ist "$host" korrekt. Default = Abacus-Variante.
PROXY_HOST_HEADER="${PROXY_HOST_HEADER:-\$http_x_original_host}"
# Python-Interpreter für die venv-Erstellung.
PYTHON_BIN="${PYTHON_BIN:-python3}"

# Abgeleitete Pfade.
VENV_DIR="${PROJECT_DIR}/venv"
VENV_PY="${VENV_DIR}/bin/python"
DEPLOY_DIR="${PROJECT_DIR}/deploy"
VHOST_SRC="${DEPLOY_DIR}/logwatch-dash.conf"
SERVICE_SRC="${DEPLOY_DIR}/logwatch-dashboard.service"
DIGEST_SERVICE_SRC="${DEPLOY_DIR}/logwatch-digests.service"
DIGEST_TIMER_SRC="${DEPLOY_DIR}/logwatch-digests.timer"

# Defaults, die in den mitgelieferten Vorlagen stehen (für die Ersetzung).
_DEF_PROJECT_DIR="/home/ubuntu/logwatch-dashboard"
_DEF_SERVICE_USER="ubuntu"
_DEF_PORT="8070"
_DEF_SERVER_NAME="logwatch-dash.vm.internal"
_DEF_HOST_HEADER='$http_x_original_host'

log()  { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[!]\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[1;31m[x]\033[0m %s\n' "$*" >&2; exit 1; }

# sudo-Wrapper: falls schon root, direkt ausführen.
if [ "$(id -u)" -eq 0 ]; then SUDO=""; else SUDO="sudo"; fi

# ----------------------------------------------------------------------------
# 0. Vorbedingungen
# ----------------------------------------------------------------------------
log "Projektverzeichnis: ${PROJECT_DIR}"
[ -f "${PROJECT_DIR}/init_db.py" ] || die "init_db.py nicht gefunden – PROJECT_DIR falsch?"
[ -f "${PROJECT_DIR}/requirements.txt" ] || die "requirements.txt nicht gefunden."
[ -f "${PROJECT_DIR}/.env" ] || warn ".env fehlt noch – bitte deploy/.env.example nach .env kopieren und ausfüllen (DATABASE_URL, SECRET_KEY, UPLOAD_TOKEN, ADMIN_PASSWORD)."

# ----------------------------------------------------------------------------
# 1. virtuelle Umgebung + Abhängigkeiten
# ----------------------------------------------------------------------------
if [ ! -x "${VENV_PY}" ]; then
  log "Lege virtuelle Umgebung an: ${VENV_DIR}"
  "${PYTHON_BIN}" -m venv "${VENV_DIR}"
else
  log "venv vorhanden – überspringe Anlage."
fi
log "Installiere/aktualisiere Abhängigkeiten …"
"${VENV_PY}" -m pip install --upgrade pip >/dev/null
"${VENV_PY}" -m pip install -r "${PROJECT_DIR}/requirements.txt"

# ----------------------------------------------------------------------------
# 2. Datenbank initialisieren (idempotent, löscht keine Daten)
# ----------------------------------------------------------------------------
if [ -f "${PROJECT_DIR}/.env" ]; then
  log "Initialisiere Datenbank (idempotent) …"
  ( cd "${PROJECT_DIR}" && "${VENV_PY}" init_db.py )
else
  warn "DB-Initialisierung übersprungen – keine .env vorhanden."
fi

# ----------------------------------------------------------------------------
# 3. Rendern der Units/vhost (nur bei abweichender Konfiguration)
# ----------------------------------------------------------------------------
# Wenn alle Werte den Vorlagen-Defaults entsprechen, werden die mitgelieferten
# Dateien per Symlink eingebunden (Restore-Point-freundlich auf der Abacus-VM).
# Bei abweichender Konfiguration werden angepasste Dateien nach deploy/.generated
# geschrieben und von dort verlinkt.
GEN_DIR="${DEPLOY_DIR}/.generated"
need_render=0
if [ "${PROJECT_DIR}" != "${_DEF_PROJECT_DIR}" ] \
   || [ "${SERVICE_USER}" != "${_DEF_SERVICE_USER}" ] \
   || [ "${APP_PORT}" != "${_DEF_PORT}" ] \
   || [ "${SERVER_NAME}" != "${_DEF_SERVER_NAME}" ] \
   || [ "${PROXY_HOST_HEADER}" != "${_DEF_HOST_HEADER}" ]; then
  need_render=1
fi

render() {
  # render <quelle> <ziel> – ersetzt die Default-Werte durch die Konfiguration.
  local src="$1" dst="$2"
  sed -e "s#${_DEF_PROJECT_DIR}#${PROJECT_DIR}#g" \
      -e "s#User=${_DEF_SERVICE_USER}#User=${SERVICE_USER}#g" \
      -e "s#--port ${_DEF_PORT}#--port ${APP_PORT}#g" \
      -e "s#127.0.0.1:${_DEF_PORT}#127.0.0.1:${APP_PORT}#g" \
      -e "s#server_name ${_DEF_SERVER_NAME}#server_name ${SERVER_NAME}#g" \
      -e "s#\$http_x_original_host#${PROXY_HOST_HEADER}#g" \
      "${src}" > "${dst}"
}

if [ "${need_render}" -eq 1 ]; then
  log "Konfiguration weicht von den Vorlagen ab – erzeuge angepasste Dateien in ${GEN_DIR}"
  mkdir -p "${GEN_DIR}"
  render "${SERVICE_SRC}"        "${GEN_DIR}/logwatch-dashboard.service"
  render "${DIGEST_SERVICE_SRC}" "${GEN_DIR}/logwatch-digests.service"
  render "${DIGEST_TIMER_SRC}"   "${GEN_DIR}/logwatch-digests.timer"
  render "${VHOST_SRC}"          "${GEN_DIR}/logwatch-dash.conf"
  SERVICE_LINK="${GEN_DIR}/logwatch-dashboard.service"
  DIGEST_SERVICE_LINK="${GEN_DIR}/logwatch-digests.service"
  DIGEST_TIMER_LINK="${GEN_DIR}/logwatch-digests.timer"
  VHOST_LINK="${GEN_DIR}/logwatch-dash.conf"
else
  log "Konfiguration entspricht den Vorlagen – verwende die mitgelieferten Dateien direkt."
  SERVICE_LINK="${SERVICE_SRC}"
  DIGEST_SERVICE_LINK="${DIGEST_SERVICE_SRC}"
  DIGEST_TIMER_LINK="${DIGEST_TIMER_SRC}"
  VHOST_LINK="${VHOST_SRC}"
fi

# ----------------------------------------------------------------------------
# 4. systemd-Units verlinken + aktivieren
# ----------------------------------------------------------------------------
log "Verknüpfe systemd-Units nach /etc/systemd/system …"
${SUDO} ln -sf "${SERVICE_LINK}"        /etc/systemd/system/logwatch-dashboard.service
${SUDO} ln -sf "${DIGEST_SERVICE_LINK}" /etc/systemd/system/logwatch-digests.service
${SUDO} ln -sf "${DIGEST_TIMER_LINK}"   /etc/systemd/system/logwatch-digests.timer
${SUDO} systemctl daemon-reload
${SUDO} systemctl enable --now logwatch-dashboard.service
${SUDO} systemctl enable --now logwatch-digests.timer
# Web-Dienst nach (möglicher) Code-Aktualisierung neu starten.
${SUDO} systemctl restart logwatch-dashboard.service

# ----------------------------------------------------------------------------
# 5. nginx-vhost verlinken + neu laden
# ----------------------------------------------------------------------------
if command -v nginx >/dev/null 2>&1; then
  log "Verknüpfe nginx-vhost nach /etc/nginx/conf.d …"
  ${SUDO} ln -sf "${VHOST_LINK}" /etc/nginx/conf.d/logwatch-dash.conf
  ${SUDO} nginx -t
  ${SUDO} systemctl reload nginx
else
  warn "nginx nicht gefunden – vhost nicht verlinkt. Reverse-Proxy bitte manuell einrichten (Ziel 127.0.0.1:${APP_PORT})."
fi

# ----------------------------------------------------------------------------
# 6. Verifikation
# ----------------------------------------------------------------------------
log "Prüfe lokale Erreichbarkeit …"
sleep 2
if curl -fsS "http://127.0.0.1:${APP_PORT}/healthz" >/dev/null 2>&1; then
  log "OK – Dashboard antwortet auf 127.0.0.1:${APP_PORT}/healthz"
else
  warn "Healthcheck fehlgeschlagen. Logs prüfen: journalctl -u logwatch-dashboard -n 50 --no-pager"
fi

log "Fertig. Status: systemctl status logwatch-dashboard  |  Timer: systemctl list-timers logwatch-digests.timer"
