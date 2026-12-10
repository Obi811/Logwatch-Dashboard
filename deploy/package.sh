#!/usr/bin/env bash
#
# LogWatch Dashboard – Packaging-Skript
# -------------------------------------
# Erzeugt ein sauberes Deploy-Archiv (tar.gz) aus dem Git-Stand. Verwendet
# `git archive`, sodass ausschließlich versionierte Dateien einfließen und
# venv/, .git/, __pycache__/, .env, Obi811_zugangsdaten.txt usw. automatisch
# außen vor bleiben. Zusätzlich sind reine Entwicklungs-/Scratch-Dateien über
# `.gitattributes` (export-ignore) vom Archiv ausgenommen (Tests, CI, die
# Plattform-Datei .abacus.donotdelete).
#
# Aufruf:
#   deploy/package.sh            # Archiv aus HEAD, Version aus VERSION-Datei
#   deploy/package.sh v0.2.0     # Archiv aus einem bestimmten Tag/Commit
#
# Ergebnis: dist/logwatch-dashboard-<version>.tar.gz
# (enthält ein Oberverzeichnis logwatch-dashboard-<version>/)

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${PROJECT_DIR}"

REF="${1:-HEAD}"

# Version ermitteln: bei einem Tag v* die Zahl daraus, sonst aus VERSION-Datei.
if [[ "${REF}" =~ ^v([0-9].*)$ ]]; then
  VERSION="${BASH_REMATCH[1]}"
else
  VERSION="$(git show "${REF}:VERSION" 2>/dev/null | tr -d '[:space:]' || cat VERSION | tr -d '[:space:]')"
fi
[ -n "${VERSION}" ] || VERSION="0.0.0"

NAME="logwatch-dashboard-${VERSION}"
OUT_DIR="${PROJECT_DIR}/dist"
OUT_FILE="${OUT_DIR}/${NAME}.tar.gz"

mkdir -p "${OUT_DIR}"

echo "==> Baue Archiv aus Ref '${REF}' (Version ${VERSION})"
git archive --format=tar.gz --prefix="${NAME}/" -o "${OUT_FILE}" "${REF}"

echo "==> Fertig: ${OUT_FILE}"
echo "    Inhalt (Auszug):"
# Hinweis: Unter `set -o pipefail` würde `tar ... | head` scheitern, sobald
# `head` die Pipe vorzeitig schließt (tar: write error / SIGPIPE). Deshalb die
# reine Vorschau-Ausgabe von pipefail entkoppeln (|| true).
tar -tzf "${OUT_FILE}" | head -n 30 || true
echo "    Gesamtzahl Einträge: $(tar -tzf "${OUT_FILE}" | wc -l)"
