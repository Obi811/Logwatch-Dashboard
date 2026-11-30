# Deploypaket – LogWatch Dashboard

Dieses Verzeichnis enthält alles, um das Dashboard auf einem frischen Linux-Server
mit SSH-Zugang (systemd + nginx + PostgreSQL) zu installieren und zu aktualisieren.

Inhalt:

| Datei | Zweck |
|-------|-------|
| `install.sh` | Idempotenter Installer/Updater (venv, Requirements, DB-Init, systemd, nginx). |
| `package.sh` | Baut ein sauberes Deploy-Archiv (`dist/logwatch-dashboard-<version>.tar.gz`). |
| `.env.example` | Vorlage für die `.env` mit allen vom Code gelesenen Variablen. |
| `logwatch-dashboard.service` | systemd-Unit für den Web-Dienst (uvicorn, Port 8070). |
| `logwatch-digests.service` | systemd-Oneshot für den Sammelbericht-Versand. |
| `logwatch-digests.timer` | systemd-Timer (täglich 06:00 UTC) für die Sammelberichte. |
| `logwatch-dash.conf` | nginx-vhost (Reverse-Proxy auf 127.0.0.1:8070). |

> Das installierbare Archiv wird zusätzlich automatisch über die GitHub-Action
> **„Release-Archiv"** gebaut und bei jedem Tag `v*` an das zugehörige GitHub-Release
> angehängt (siehe unten „Bezugsquelle des Archivs").

---

## 1. Voraussetzungen

Auf dem Zielserver (Ubuntu/Debian empfohlen):

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip nginx curl
# PostgreSQL: entweder lokal installieren ...
sudo apt install -y postgresql
# ... oder eine gehostete PostgreSQL-Datenbank verwenden (nur DATABASE_URL nötig).
```

- Ein Benutzer mit `sudo`-Rechten, unter dem der Dienst läuft (Standard: `ubuntu`).
- Eine erreichbare PostgreSQL-Datenbank (lokal oder gehostet).
- Optional eine Domain, die per DNS auf den Server zeigt (für den nginx-vhost).

---

## 2. Bezugsquelle des Archivs

Zwei Wege:

**A) Aus einem GitHub-Release (empfohlen):**
Jeder Tag `v*` löst die Action „Release-Archiv" aus. Lade das angehängte
`logwatch-dashboard-<version>.tar.gz` herunter und entpacke es auf dem Server:

```bash
tar -xzf logwatch-dashboard-<version>.tar.gz
cd logwatch-dashboard-<version>
```

**B) Selbst bauen** (aus einem Git-Checkout):

```bash
deploy/package.sh            # Archiv aus HEAD
deploy/package.sh v0.2.0     # Archiv aus einem bestimmten Tag
# Ergebnis: dist/logwatch-dashboard-<version>.tar.gz
```

---

## 3. Konfiguration (`.env`)

Im Projektverzeichnis die Vorlage kopieren und ausfüllen:

```bash
cp deploy/.env.example .env
nano .env
```

Pflichtwerte: `DATABASE_URL`, `SECRET_KEY`, `UPLOAD_TOKEN`, `ADMIN_PASSWORD`.
Alle Variablen sind in `.env.example` kommentiert. Die echte `.env` wird nicht
eingecheckt und ist nicht Teil des Archivs.

### Datenbank anlegen (nur bei lokalem PostgreSQL)

```bash
sudo -u postgres psql -c "CREATE USER logwatch WITH PASSWORD 'GEHEIM';"
sudo -u postgres psql -c "CREATE DATABASE logwatch OWNER logwatch;"
# In der .env dann:
# DATABASE_URL=postgresql://logwatch:GEHEIM@127.0.0.1:5432/logwatch
```

Bei einer gehosteten DB genügt deren fertige `DATABASE_URL`.

---

## 4. Installation ausführen

```bash
# Standardwerte (passen zur Abacus-VM: User ubuntu, Port 8070,
# server_name logwatch-dash.vm.internal):
sudo -E bash deploy/install.sh
```

Für einen eigenen Server mit echter Domain die Konfiguration per Umgebungs-
variablen überschreiben:

```bash
SERVER_NAME=logwatch.example.com \
PROXY_HOST_HEADER='$host' \
SERVICE_USER=ubuntu \
APP_PORT=8070 \
sudo -E bash deploy/install.sh
```

`install.sh` ist **mehrfach ausführbar** und macht:

1. venv anlegen (falls fehlend) + Requirements installieren.
2. `init_db.py` ausführen – **idempotent**, legt nur fehlende Tabellen/Codes an
   und löscht keine Daten (auch keine Prod-Daten).
3. systemd-Units nach `/etc/systemd/system` verlinken, `daemon-reload`,
   `enable --now` für Dienst und Digest-Timer, Dienst neu starten.
4. nginx-vhost nach `/etc/nginx/conf.d` verlinken, `nginx -t` + reload.
5. Healthcheck gegen `127.0.0.1:<port>/healthz`.

> Weichen die Variablen von den Vorlagen-Defaults ab, erzeugt das Skript
> angepasste Unit-/vhost-Dateien unter `deploy/.generated/` und verlinkt diese –
> die mitgelieferten Vorlagen bleiben unverändert.

---

## 5. Prüfen

```bash
systemctl status logwatch-dashboard --no-pager
systemctl list-timers logwatch-digests.timer --no-pager
curl -s http://127.0.0.1:8070/healthz
# über nginx (server_name entsprechend anpassen):
curl -s -H 'Host: logwatch-dash.vm.internal' http://localhost/login | grep -i anmeldung
```

Logs:

```bash
journalctl -u logwatch-dashboard -n 50 --no-pager
journalctl -u logwatch-digests.service -n 50 --no-pager
```

---

## 6. Domain / TLS

- Der vhost lauscht auf Port 80 und proxyt auf die App. Auf der Abacus-VM
  terminiert die Plattform HTTPS vorgelagert; auf einem eigenen Server TLS z.B.
  per Certbot ergänzen:

  ```bash
  sudo apt install -y certbot python3-certbot-nginx
  sudo certbot --nginx -d logwatch.example.com
  ```

- `server_name` und (bei eigener Domain) `PROXY_HOST_HEADER='$host'` setzen,
  damit die App den echten Host sieht.

---

## 7. Update-Vorgang

1. Neues Archiv beziehen/entpacken (oder `git pull` im Checkout).
2. `.env` bleibt bestehen (nicht im Archiv enthalten).
3. Erneut `sudo -E bash deploy/install.sh` ausführen – Requirements werden
   aktualisiert, `init_db.py` zieht neue Tabellen/Spalten/Codes idempotent nach,
   der Dienst wird neu gestartet.

---

## 8. Sammelberichte (Digests)

Der tägliche Timer `logwatch-digests.timer` wird vom Installer aktiviert und ruft
`python -m app.send_digests` auf; die Fälligkeit (wöchentlich/monatlich je Kunde)
entscheidet das Skript selbst (idempotent). Auf klassischem Webspace ohne systemd
steht im Haupt-`README.md` (Abschnitt „Automatischer Versand / Cronjob") die
Cron-Variante – diese hier nicht zusätzlich einrichten.
