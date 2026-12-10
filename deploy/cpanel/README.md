# LogWatch Dashboard auf cPanel / Host Europe (WebHosting Deluxe)

Diese Anleitung beschreibt Schritt für Schritt, wie das LogWatch-Dashboard als
**Hauptversion** auf einem Shared-Hosting-Paket mit **cPanel** (Host Europe
„WebHosting Deluxe") unter der Subdomain **logwatch.obitron.de** installiert wird.

Das Dashboard läuft dabei unter **Phusion Passenger** („Setup Python App",
WSGI) und nutzt die bei Host Europe verfügbare **MariaDB/MySQL**-Datenbank.
Es ist **dieselbe Codebasis** wie auf der VM-Installation (PostgreSQL) – es gibt
keinen Fork. Die Datenbank wird allein über die `DATABASE_URL` gewählt.

> **Voraussetzungen auf dem Paket:** Python-App-Unterstützung (Passenger),
> MySQL/MariaDB, Cron-Jobs, SSH ist hilfreich, aber nicht zwingend (es geht auch
> rein über die cPanel-Oberfläche + Terminal in „Setup Python App").

---

## 1. Subdomain anlegen

1. In cPanel → **Domains** (bzw. **Subdomains**) die Subdomain
   `logwatch.obitron.de` anlegen.
2. Als **Document Root** z.B. `logwatch.obitron.de` wählen (cPanel schlägt das
   automatisch vor). Dieser Ordner wird später durch die Python-App ersetzt bzw.
   überschrieben – das ist in Ordnung.

## 2. Datenbank (MariaDB/MySQL) anlegen

1. In cPanel → **MySQL®-Datenbanken**:
   - Neue **Datenbank** anlegen (z.B. `logwatch`). Der echte Name erhält bei
     Host Europe automatisch ein Präfix, z.B. `db1234567_logwatch`.
   - Neuen **Benutzer** anlegen (z.B. `logwatch`) und ein **starkes Passwort**
     vergeben. Auch hier kommt ein Präfix dazu.
   - Den Benutzer der Datenbank zuordnen und **ALL PRIVILEGES** vergeben.
2. Notiere dir: **Datenbankname**, **Benutzername**, **Passwort**. Der **Host**
   ist bei Host Europe in der Regel `localhost`.

## 3. Dateien hochladen

Lade das Deploypaket in das Anwendungsverzeichnis (z.B.
`/home/DEINUSER/logwatch.obitron.de/`).

- **Variante A (Release-Archiv, empfohlen):** Auf GitHub unter **Releases** das
  passende `logwatch-dashboard-<version>.tar.gz` herunterladen (siehe
  Abschnitt „Releases" in der Haupt-`README.md`) und in cPanel über den
  **Dateimanager** hochladen und **extrahieren**. Den Inhalt des entpackten
  Ordners `logwatch-dashboard-<version>/` in das Anwendungsverzeichnis legen
  (sodass `passenger_wsgi.py` direkt im Anwendungs-Root liegt).
- **Variante B (git):** Falls SSH/git verfügbar ist, das Repo direkt klonen.

Wichtig: `passenger_wsgi.py`, der Ordner `app/`, `init_db.py`, `requirements.txt`
und `data/error_codes_seed.json` müssen im Anwendungs-Root vorhanden sein.

## 4. Python-App in cPanel einrichten („Setup Python App")

1. cPanel → **Setup Python App** → **Create Application**.
2. Einstellungen:
   - **Python version:** möglichst neu (z.B. 3.11; mindestens 3.10).
   - **Application root:** das Verzeichnis mit `passenger_wsgi.py`
     (z.B. `logwatch.obitron.de`).
   - **Application URL:** `logwatch.obitron.de`.
   - **Application startup file:** `passenger_wsgi.py`.
   - **Application Entry point:** `application`.
3. **Create** klicken. cPanel legt eine virtuelle Umgebung an und zeigt oben eine
   Zeile wie:
   `source /home/DEINUSER/virtualenv/logwatch.obitron.de/3.11/bin/activate`.
   **Diesen Pfad merken** (wird für Cron und die Installation gebraucht).

## 5. Abhängigkeiten installieren & Konfiguration (.env)

1. Im Bereich **Setup Python App** gibt es ein Feld, um ins virtuelle
   Environment zu wechseln – oder nutze das cPanel-**Terminal**:
   ```bash
   source /home/DEINUSER/virtualenv/logwatch.obitron.de/3.11/bin/activate
   cd /home/DEINUSER/logwatch.obitron.de
   pip install -r requirements.txt
   ```
   (Alternativ bietet „Setup Python App" einen Button, um `requirements.txt`
   automatisch zu installieren.)
2. **.env anlegen:** `deploy/cpanel/.env.example` nach `.env` ins Anwendungs-Root
   kopieren und ausfüllen:
   ```bash
   cp deploy/cpanel/.env.example .env
   ```
   Dann `.env` im Dateimanager/Editor bearbeiten. Mindestens setzen:
   - `DATABASE_URL=mysql://DBUSER:PASSWORT@localhost:3306/DBNAME`
     (mit den echten, präfixierten Namen aus Schritt 2)
   - `ADMIN_USER`, `ADMIN_PASSWORD` (Erst-Admin)
   - `UPLOAD_TOKEN` (identisch zum Windows-Client)
   - `SECRET_KEY` (lang & zufällig; z.B.
     `python -c "import secrets; print(secrets.token_urlsafe(48))"`)
   - `PUBLIC_HOST=logwatch.obitron.de`
   - `ALLOWED_HOSTS=logwatch.obitron.de,www.logwatch.obitron.de`
   - `SESSION_COOKIE_SECURE=1` (sobald HTTPS aktiv ist, siehe Schritt 8)

   > Der Treiber `mysql+pymysql` und `charset=utf8mb4` werden automatisch
   > ergänzt – es genügt die `mysql://`-Form.

## 6. Datenbank initialisieren (Tabellen + Fehlercode-Katalog)

Im aktivierten Environment im Anwendungs-Root:
```bash
python init_db.py
```
Das legt alle Tabellen an, seedet die 2343 Fehlercodes aus
`data/error_codes_seed.json` und erstellt den Admin aus der `.env`.
Das Skript ist **idempotent** – ein erneuter Lauf ist unschädlich und bewahrt
bestehende `notify`-Flags.

## 7. App starten / neu laden

In „Setup Python App" auf **Restart** klicken. Passenger lädt
`passenger_wsgi.py`. Danach `https://logwatch.obitron.de` im Browser öffnen und
mit den Admin-Zugangsdaten anmelden.

> **Neustart nach Code-Änderungen:** Passenger lädt neu, wenn die Datei
> `tmp/restart.txt` im Anwendungs-Root „berührt" wird:
> ```bash
> mkdir -p tmp && touch tmp/restart.txt
> ```

## 8. HTTPS aktivieren

cPanel → **SSL/TLS Status** → für `logwatch.obitron.de` ein (Let's-Encrypt-)
Zertifikat ausstellen/„Run AutoSSL". Anschließend in der `.env`
`SESSION_COOKIE_SECURE=1` setzen und die App neu laden (Schritt 7). Die App
erkennt HTTPS automatisch über die Proxy-Header (`X-Forwarded-Proto`).

## 9. Digest-Mails per Cron (statt systemd-Timer)

Auf der VM läuft der Sammelversand über einen systemd-Timer. Auf cPanel
übernimmt das ein **Cron-Job** mit dem mitgelieferten Wrapper
`deploy/cpanel/run_digests.sh`.

1. Trage den Pfad zum venv-Python in die `.env` ein (oben in Schritt 5):
   ```
   VENV_PYTHON=/home/DEINUSER/virtualenv/logwatch.obitron.de/3.11/bin/python
   ```
2. cPanel → **Cron Jobs** → neuen Job anlegen, z.B. **täglich 06:00 Uhr**:
   ```
   0 6 * * *  /home/DEINUSER/logwatch.obitron.de/deploy/cpanel/run_digests.sh
   ```
   Der Wrapper aktiviert automatisch das richtige Python, führt
   `python -m app.send_digests` aus und schreibt ein Protokoll nach
   `data/digests.log`. Der Versand ist idempotent (steuert sich über
   `last_digest_sent_at`), ein zusätzlicher Lauf schadet also nicht.

## 10. Updates einspielen

1. Neues Release-Archiv hochladen/entpacken bzw. Dateien aktualisieren
   (`.env` und `data/` NICHT überschreiben).
2. Abhängigkeiten aktualisieren: `pip install -r requirements.txt`.
3. Schema/Seed aktualisieren: `python init_db.py` (idempotent).
4. App neu laden: `touch tmp/restart.txt` bzw. **Restart** in „Setup Python App".

---

## Hinweise & Fehlersuche

- **500er direkt nach dem Start:** meist ein Fehler in der `.env` (z.B. falsche
  `DATABASE_URL`) oder fehlende Abhängigkeiten. Das Passenger-/App-Log findet
  sich je nach Paket unter `logs/` bzw. `stderr.log` im Anwendungs-Root oder im
  cPanel-Bereich **Errors**.
- **Upload vom Windows-Client schlägt fehl:** `UPLOAD_TOKEN` in `.env` und im
  Client müssen identisch sein; die Upload-URL zeigt auf
  `https://logwatch.obitron.de/api/...`.
- **Keine Mails:** SMTP primär im Dashboard unter **SMTP** hinterlegen
  (in der DB, Passwort wird verschlüsselt gespeichert). Alternativ SMTP-Fallback
  über die `.env` (siehe `.env.example`).
- **Zeichen/Umlaute:** die DB wird automatisch mit `utf8mb4` angesprochen.
- **Die VM-Installation (PostgreSQL) bleibt unberührt** – beide Installationen
  nutzen denselben Code; die Datenbank wird allein über `DATABASE_URL` bestimmt.
