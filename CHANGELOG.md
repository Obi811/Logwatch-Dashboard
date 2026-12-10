# Changelog

Alle nennenswerten Änderungen am LogWatch-Dashboard werden in dieser Datei
dokumentiert.

Das Format orientiert sich an [Keep a Changelog](https://keepachangelog.com/de/1.1.0/),
und das Projekt folgt der [Semantischen Versionierung](https://semver.org/lang/de/).

## [Unveröffentlicht]

## [0.5.0] – 2026-12-10
### Hinzugefügt
- **TeamViewer-ID je Maschine:** Neues Feld `teamviewer_id` am Modell `Machine`
  (maschinenweit, getrennt von der je Hardware gemeldeten TeamViewer-ID im
  Fingerprint). Additiv per Mini-Migration in `init_db.py`
  (`ALTER TABLE machines ADD COLUMN IF NOT EXISTS teamviewer_id`) – bestehende
  Daten bleiben erhalten. Das Feld nimmt wahlweise die feste TeamViewer-Geräte-ID
  oder eine QuickConnect-Session-ID auf (freier Text, max. 64 Zeichen).
- **Anzeige der TeamViewer-ID bei jeder Maschine:** in der Maschinenliste
  (`/machines`, neue Spalte) und auf der Maschinen-Detailseite (`/machines/{id}`).
  Nicht gesetzt wird als „—" angezeigt.
- **Admin kann die TeamViewer-ID pro Maschine pflegen:** neues Formular auf der
  Detailseite + Handler `POST /machines/{id}/teamviewer-id` (nur Admin). Leer
  speichern entfernt die ID.
- **Kundensuche (Techniker):** Suchfeld auf `/customers` mit Query-Parameter `q`
  (case-insensitive Teilstring über Name, E-Mail und Ansprechpartner).
- **Kunden-Detailseite `GET /customers/{id}`** (nur Admin): zeigt die Stammdaten
  des Kunden und alle seine Maschinen – jeweils mit Link zur Maschinen-Detailseite
  (inkl. TeamViewer-ID). Kundenname und Maschinenzahl in der Kundenliste verlinken
  nun auf diese Seite.
### Geändert
- **Upload-API meldet optional die TeamViewer-ID:** Die Endpunkte
  `POST /api/v1/reports`, `POST /api/v1/tool-runtimes` und
  `POST /api/v1/spindle-runtimes` nehmen jetzt ein optionales Feld `teamviewer_id`
  entgegen und speichern es an der zugehörigen Maschine. Es wird **nur gesetzt,
  wenn mitgeliefert** – ein leerer Wert überschreibt eine vorhandene ID nie. Keine
  Breaking Changes an bestehenden Feldern; Token-Auth (`X-Upload-Token`)
  unverändert. Die REST-Schemas `MachineSummary`/`MachineDetail` enthalten das Feld
  `teamviewer_id`.

## [0.4.0] – 2026-12-10
### Hinzugefügt
- **Spindel-Laufzeiten (CNC):** Neue Tabellen `spindle_runtimes` (Modell
  `SpindleRuntime`) und `spindle_speed_runtimes` (Modell `SpindleSpeedRuntime`).
  `spindle_runtimes` erfasst je Maschine und Spindel-Nummer (aus dem Abschnitt
  `[WorkTime_Spindle_N]` der `Spindle.LOG`) die Gesamtlaufzeit in Sekunden –
  Eindeutigkeit über (`machine_id`, `spindle_no`), Uploads aktualisieren sie per
  **UPSERT**. `spindle_speed_runtimes` speichert die Aufschlüsselung nach
  Drehzahl (`speed_label`, z.B. `"6000"` oder `"Unknown"`) mit der jeweiligen
  Laufzeit; die Zeilen einer Spindel werden bei jedem Upload vollständig ersetzt.
  Typen sind DB-neutral (SQLite/PostgreSQL/MySQL).
- **Neuer Upload-Endpunkt `POST /api/v1/spindle-runtimes`** (Token-geschützt per
  `X-Upload-Token`, **KEIN Login** – identisch zum Werkzeug-Upload). Erwartet ein
  JSON mit `machine_id` und einer Liste `spindles`
  (`spindle_no`, `total_runtime_s`, `speeds[]` mit `label`/`runtime_s`). Die
  Maschine wird bei unbekannter `machine_id` automatisch registriert. Antwort ist
  eine kurze Zusammenfassung (`spindles_stored`, `speeds_stored`). Die Spindel
  kennt **kein Limit** – daher keine Überschreitungslogik und keine E-Mail.
- **Anzeige „Spindel-Laufzeiten"** auf der Maschinen-Detailseite
  (`/machines/{id}`), direkt nach den Werkzeug-Laufzeiten: je Spindel die
  Gesamtlaufzeit als `HH:MM:SS` und der Zeitpunkt der letzten Aktualisierung,
  darunter eine nach Laufzeit absteigend sortierte Tabelle der Drehzahlen mit
  Laufzeit (`HH:MM:SS`) und prozentualem Anteil. Ohne Daten erscheint „Noch keine
  Spindel-Laufzeiten empfangen.".
- **Werkzeug-Laufzeiten (CNC):** Neue Tabelle `tool_runtimes` (Modell
  `ToolRuntime`) erfasst je Maschine und Werkzeug-Nummer (Abschnittsindex der
  `ToolProperties.INI`, 0..128) die Ist- und Max-Laufzeit (in Sekunden), den
  Werkzeugtyp, die durchschnittliche Zeit pro Einheit und den Durchmesser.
  Eindeutigkeit über (`machine_id`, `tool_no`) – Uploads aktualisieren je
  Werkzeug per **UPSERT**. Typen sind DB-neutral (SQLite/PostgreSQL/MySQL).
- **Neuer Upload-Endpunkt `POST /api/v1/tool-runtimes`** (Token-geschützt per
  `X-Upload-Token`, **KEIN Login** – identisch zum Report-Upload). Erwartet ein
  JSON mit `machine_id` und einer Liste `tools`
  (`tool_no`, `type`, `act_runtime_s`, `max_runtime_s`, `avg_time_per_unit_s`,
  `diameter`). Fehlende optionale Felder sind unkritisch. Antwort ist eine kurze
  Zusammenfassung (`stored`, Liste der überschrittenen `overruns`).
- **Anzeige „Werkzeug-Laufzeiten"** auf der Maschinen-Detailseite
  (`/machines/{id}`): Tabelle nach Werkzeug-Nr. sortiert mit Typ, Laufzeit und
  Max-Laufzeit (jeweils als `HH:MM:SS`), Auslastung in % sowie ⚠️-Markierung und
  Hervorhebung überschrittener Zeilen. Dazu der Zeitpunkt der letzten
  Aktualisierung. Ohne Daten erscheint „Noch keine Laufzeitdaten übertragen.".
- **Optionale E-Mail-Benachrichtigung bei Laufzeitüberschreitung:** Neues
  Maschinen-Flag `notify_tool_runtime` (Standard **aus**) mit Umschalter auf der
  Detailseite (nur Admin). Ist es aktiv, SMTP konfiguriert und die Maschine einem
  Kunden zugeordnet, wird bei einem Upload mit Überschreitung **eine** Sammel-Mail
  (alle betroffenen Werkzeuge) an den Kunden gesendet. Der Versand ist
  „best effort" und bricht den Upload nie ab.

### Geändert
- Versionskennung der `style.css` angehoben (`?v=20261210a`), damit die neue
  Hervorhebung überschrittener Werkzeug-Zeilen nicht durch zwischengespeichertes
  CSS verdeckt wird.

## [0.3.0] – 2026-12-10
### Hinzugefügt
- **DSGVO – Login-Härtung (Sicherheit der Verarbeitung, Art. 32):** Neues Modul
  `app/login_guard.py` mit einem prozessinternen **Brute-Force-/Rate-Limit-Schutz**
  (`LoginRateLimiter`): Nach `LOGIN_MAX_ATTEMPTS` Fehlversuchen (Standard `5`, je
  Kombination aus Client-IP und Benutzername) wird der Login für
  `LOGIN_LOCKOUT_SECONDS` (Standard `300`) gesperrt – der Endpoint antwortet dann
  mit HTTP `429` und `Retry-After`-Header. `LOGIN_MAX_ATTEMPTS=0` deaktiviert die
  Sperre (bisheriges Verhalten). Das **Session-Cookie** erhält nun ein
  konfigurierbares `SameSite`-Attribut (`SESSION_COOKIE_SAMESITE`, Standard `lax`,
  erlaubt `lax`/`strict`/`none`) zur CSRF-Abschwächung. Zusätzlich ein optionales
  einfaches **Login-Audit-Log** (`LOGIN_AUDIT_LOG`, Dateipfad; leer = aus), das
  erfolgreiche und fehlgeschlagene Login-Versuche protokolliert. Bestehende
  Authentifizierung bleibt unverändert; alles testabgedeckt.
- **DSGVO – Log-/Daten-Anonymisierung (Datenminimierung, Art. 5):** Neues Modul
  `app/anonymize.py` mit konfigurierbaren Funktionen zum **Anonymisieren**
  (Windows-Benutzernamen/-Pfade, IP-Adressen, E-Mail-Adressen in Freitext) und
  **Pseudonymisieren** (deterministisch, gesalzen) von Hostnamen und optional
  Hardware-/TeamViewer-IDs. Optionaler **Import-Hook** über die neue
  Umgebungsvariable `ANONYMIZE_ON_IMPORT` (Standard `0` = aus → bestehendes
  Verhalten unverändert): ist er aktiv, werden Fehlerzeilen bereinigt und
  Hostnamen schon beim Upload pseudonymisiert. Zusätzlich ein cron-/timer-fähiges
  Kommando `python -m app.anonymize_reports` (`--dry-run`, `--no-lines`,
  `--no-hostname`, `--pseudonymize-hardware`), das bereits gespeicherte Berichte
  nachträglich bereinigt. Alles testabgedeckt; Hardware-/TeamViewer-IDs bleiben
  standardmäßig unberührt, da sie für die Kopier-Erkennung benötigt werden.
- **DSGVO – Datenexport (Betroffenenauskunft / Datenportabilität, Art. 15/20):**
  Neue Admin-Funktion, die alle zu einem Kunden bzw. einer Maschine gespeicherten
  Daten strukturiert exportiert. Endpoints `GET /customers/{id}/export` (JSON,
  inkl. Maschinen, Fehlerberichten, Kommentaren, Hardware-Fingerprints und
  verknüpften Login-Konten – **ohne** Passwort-Hashes), `GET /customers/{id}/export.csv`
  (flache Berichtsliste als CSV) sowie `GET /machines/{id}/export` (JSON je
  Maschine). In der Kundenverwaltung stehen dafür die Links „Export JSON" und
  „Export CSV". Löschlogik/Aufbereitung in `app/export_data.py` (testbar).
- **DSGVO – Vollständige (harte) Kundenlöschung (Recht auf Löschung, Art. 17):**
  Zusätzlich zur bisherigen Standardlöschung (entkoppelt Maschinen/Logins per
  `SET NULL`, behält die Berichte) gibt es jetzt eine bewusste Admin-Aktion, die
  einen Kunden **vollständig** entfernt: inklusive seiner Maschinen, deren
  Fehlerberichte, Kommentare, Hardware-Fingerprints und der Logdateien auf der
  Platte. Umgesetzt als eigener Endpoint `POST /customers/{id}/delete-hard`
  (Löschlogik in `app/deletion.py`, testbar) und als getrennter Button
  „Vollständig löschen" mit deutlicher Sicherheitsabfrage in der
  Kundenverwaltung. Kunden-Login-Konten werden dabei nur entkoppelt, nicht
  gelöscht. Das bisherige `SET-NULL`-Verhalten bleibt unverändert der Standard.
- **DSGVO – Automatische Löschung alter Fehlerberichte (Aufbewahrungsfrist):**
  Neue konfigurierbare Aufbewahrungsdauer über die Umgebungsvariable
  `ERROR_REPORT_RETENTION_DAYS` (Standard `0` = unbegrenzt/deaktiviert → das
  bisherige Verhalten bleibt unverändert). Werte > 0 aktivieren die Löschung von
  Fehlerberichten, die älter als die Frist sind, inklusive der zugehörigen
  Logdateien auf der Platte und der verknüpften Kommentare. Als Alter gilt der
  Eingangszeitpunkt (`received_at`). Umgesetzt in `app/retention.py`
  (Löschlogik, testbar) und als cron-/timer-fähiges Kommando
  `python -m app.purge_reports` (`--dry-run`, `--days N`). Mitgeliefert:
  systemd-Units `deploy/logwatch-retention.service` + `.timer` (täglich 03:30).
  Setzt den im Löschkonzept (`dsgvo/loeschkonzept.md`) als offen markierten Punkt um.
- **DSGVO-Dokumentation (`dsgvo/`):** neuer Unterordner mit deutschsprachigen
  Vorlagen/Arbeitshilfen zum Datenschutz – ausdrücklich **keine Rechtsberatung**
  (Hinweis in jeder Datei). Enthält: Inventar der verarbeiteten personenbezogenen
  Daten (`datenarten.md`), Datenschutzerklärung-Vorlage
  (`datenschutzerklaerung.md`), Verzeichnis von Verarbeitungstätigkeiten (VVT,
  Art. 30; `verzeichnis-verarbeitungstaetigkeiten.md`), **anbieterneutrale**
  Auftragsverarbeitung (Art. 28; `auftragsverarbeitung.md` – Host Europe nur als
  ein möglicher Kandidat, finaler Anbieter offen), technische/organisatorische
  Maßnahmen (TOM, Art. 32; `tom.md`), Aufbewahrungs-/Löschkonzept (Art. 5/17;
  `loeschkonzept.md`) und Prozess für Betroffenenrechte (`betroffenenrechte.md`).
  Reiner Dokumentations-Stand; abgeleitete technische Maßnahmen (automatische
  Löschung, vollständige Kundenlöschung, Datenexport, Log-Anonymisierung,
  Login-Härtung) sind in `TODO.md` als separate Aufgaben notiert.

## [0.2.0] – 2026-12-10
### Hinzugefügt
- **cPanel-/Shared-Hosting-Kompatibilität als Hauptversion (Host Europe
  „WebHosting Deluxe"):** Das Dashboard läuft nun aus EINER datenbank-agnostischen
  Codebasis sowohl auf der VM (PostgreSQL + systemd + nginx) als auch auf cPanel
  (MariaDB/MySQL + Phusion Passenger/WSGI + Cron). Es gibt keinen Fork; die
  Datenbank wird allein über `DATABASE_URL` gewählt. Zielsubdomain:
  `logwatch.obitron.de`.
  - **`passenger_wsgi.py` (Repo-Root):** Einstiegspunkt für Passenger „Setup
    Python App". Stellt die ASGI-App (FastAPI) via `a2wsgi` als WSGI-`application`
    bereit – ohne Änderung am Anwendungscode. Lädt zuverlässig unabhängig vom
    Arbeitsverzeichnis.
  - **Neue Abhängigkeiten:** `PyMySQL` (reiner-Python-MySQL-Treiber für Shared
    Hosting) und `a2wsgi` (ASGI→WSGI-Adapter). `psycopg` bleibt für die
    VM-Installation erhalten.
  - **DB-Treiberwahl automatisch:** `mysql://…` wird auf `mysql+pymysql://…`
    normalisiert und erhält automatisch `charset=utf8mb4`; `postgresql://` wird
    weiterhin auf `postgresql+psycopg://` normalisiert. Eigener Engine-Branch für
    MySQL (kleiner Pool, `pool_recycle` unter dem üblichen `wait_timeout`).
  - **`deploy/cpanel/`:** komplettes cPanel-Paket mit
    - `README.md` – ausführliche deutsche Schritt-für-Schritt-Anleitung
      (Subdomain, MariaDB, Upload, „Setup Python App", `.env`, `init_db.py`,
      HTTPS, Cron, Updates, Fehlersuche);
    - `.env.example` – alle Variablen inkl. MySQL-`DATABASE_URL`-Beispiel,
      `ALLOWED_HOSTS`, `SESSION_COOKIE_SECURE`, `VENV_PYTHON` (nur Platzhalter);
    - `run_digests.sh` – Cron-Wrapper, der den Digest-Versand
      (`python -m app.send_digests`) im cPanel-venv ausführt und nach
      `data/digests.log` protokolliert (venv-Pfad über `.env`/Variable
      konfigurierbar).
  - **Host-/HTTPS-Konfiguration per Env:** `ALLOWED_HOSTS` (TrustedHost-Schutz,
    Standard „*"), `SESSION_COOKIE_SECURE` (Secure-Cookie hinter HTTPS) sowie
    Auswertung der Proxy-Header (`X-Forwarded-Proto`/`-For`) für korrekte
    HTTPS-Erkennung hinter nginx (VM) bzw. Apache/Passenger (cPanel).
  - **Release-Workflow erweitert:** `release.yml` wird nun zusätzlich beim
    Veröffentlichen eines GitHub-Releases (`release: published`) ausgelöst und
    hängt das cPanel-fertige Archiv automatisch an; der manuelle Lauf
    (`workflow_dispatch`) akzeptiert einen optionalen `ref`-Parameter. Das Archiv
    enthält VM- und cPanel-Dateien (inkl. `passenger_wsgi.py`, `deploy/cpanel/`).
  - **Tests:** neue `tests/test_dialects.py` – stellt sicher, dass das Schema auf
    PostgreSQL, MySQL und SQLite gültiges DDL erzeugt, Boolean-Defaults auf MySQL
    nicht fehlerhaft als String rendern, `.ilike()` portabel bleibt, die
    `DATABASE_URL`-Normalisierung stimmt und `passenger_wsgi.application`
    aufrufbar ist.
- **Deploypaket + automatisches Release-Archiv:** Unter `deploy/` liegt nun ein
  vollständiges, wiederverwendbares Installationspaket für einen frischen
  Linux-Server (systemd + nginx + PostgreSQL).
  - **`deploy/install.sh`:** idempotenter Installer/Updater – legt das venv an,
    installiert Requirements, führt die (nicht löschende) DB-Initialisierung aus,
    verlinkt systemd-Units und nginx-vhost, aktiviert Dienst + Digest-Timer und
    prüft die Erreichbarkeit. Konfigurierbar über Variablen am Kopf bzw. per
    Umgebungsvariablen (`PROJECT_DIR`, `SERVICE_USER`, `APP_PORT`, `SERVER_NAME`,
    `PROXY_HOST_HEADER`). Bei abweichender Konfiguration werden angepasste Unit-/
    vhost-Dateien unter `deploy/.generated/` erzeugt und verlinkt.
  - **`deploy/package.sh`:** erzeugt ein sauberes Archiv
    `dist/logwatch-dashboard-<version>.tar.gz` via `git archive` (ohne venv, .git,
    `__pycache__`, `.env`, Zugangsdaten, `.abacus.donotdelete`, Tests – via
    `.gitattributes export-ignore`).
  - **`deploy/.env.example`:** alle vom Code gelesenen Env-Variablen mit
    Platzhaltern und Kommentaren (keine echten Secrets).
  - **`deploy/README.md`:** deutsche Schritt-für-Schritt-Deployment-Anleitung
    (Voraussetzungen, `.env`, DB, `install.sh`, Prüfen, Domain/TLS, Update).
  - **GitHub-Action `release.yml`:** baut bei Tag `v*` oder manuell das
    Deploy-Archiv und hängt es an das GitHub-Release an (bzw. lädt es bei
    manuellem Lauf als Artefakt hoch). Die bestehenden CI-Checks (Tests,
    Doku-Check, Security-Audit) bleiben unverändert.
- **Fehlercode-Katalog (admin-pflegbar) + zentrale Benachrichtigungssteuerung:**
  Alle bekannten Maschinen-Fehlercodes (Format `S-FFFF-N`) sind nun zentral im
  Dashboard hinterlegt; der Admin legt je Code fest, ob das Dashboard bei genau
  diesem Fehler benachrichtigt / reagiert.
  - **Datenmodell:** Neue Tabelle `error_codes` (`id`, `code` [eindeutig],
    `severity`, `facility`, `index`, `text`, `facility_name`, `notify`
    [Standard aus], `active` [Standard an], `created_at`) mit Indizes auf
    `code` (unique), `facility`, `severity` und `notify`. Anlage über
    `create_all`/`init_db.py` (rückwärtskompatibel).
  - **Seed:** Idempotentes Befüllen aus `data/error_codes_seed.json` (2343 Codes:
    2311 Fehler, 30 Warnungen, 2 Infos; 47 Facilities) direkt in `init_db.py`.
    Es werden **nur fehlende** Codes angelegt – bestehende `notify`-Einstellungen
    des Admins bleiben bei jedem erneuten Seed erhalten.
  - **Admin-Seite `/error-codes` (nur Admin):** Liste aller Codes mit **Suche**
    (Code oder Text), **Filter** (Schweregrad, Benachrichtigung an/aus) und
    **Pagination** (50/Seite). Je Code: Inline-**Umschalter** für die
    Benachrichtigung sowie Anlegen, Bearbeiten (Text/Facility/notify/aktiv) und
    Löschen. Neuer Navigationspunkt „Fehlercodes" (nur für Admins).
  - **Benachrichtigungslogik (rückwärtskompatibel):** `send_error_notification`
    verknüpft den Sofort-Mail-Versand mit dem Katalog. Enthält ein Bericht einen
    bekannten Code mit `notify=True` → Versand; enthält er ausschließlich bekannte
    Codes mit `notify=False` → zentrale Unterdrückung; enthält er **keine**
    bekannten Codes (reiner Freitext) → bisheriges Verhalten (allein das
    Kunden-Flag `notify_on_error` entscheidet). Das Kunden-Flag bleibt in allen
    Fällen zusätzliche Bedingung.
  - **Tests:** 20 neue Tests (`tests/test_error_codes.py`) für RBAC, CRUD,
    notify-Umschalter, Suche/Filter/Pagination und die dreistufige
    Benachrichtigungslogik.
- **Kundenverwaltung & E-Mail-Versand (SMTP):** Neues Admin-Modul zum Verwalten
  von **Kunden** (`/customers`) und ein automatischer sowie sofortiger
  E-Mail-Versand.
  - **Datenmodell:** Neue Tabelle `customers` (Felder: `name`/Firma, `email`
    – beide Pflicht –, `contact`/Ansprechpartner, `note`/Notiz, `notify_on_error`
    [Standard an], `digest_interval` [`none`/`weekly`/`monthly`],
    `last_digest_sent_at`, `created_at`). Neue Tabelle `smtp_settings` (eine Zeile;
    Host, Port, Benutzer, **verschlüsseltes** Passwort `password_enc`,
    Absenderadresse/-name, Sicherheit). Neue, rückwärtskompatible Spalten
    `machines.customer_id` und `users.customer_id` (beide `ADD COLUMN IF NOT
    EXISTS`, `ON DELETE SET NULL`). Maschinen ohne Kunde gelten als „intern".
  - **Rolle `kunde`:** `users.role` kennt nun zusätzlich `kunde`. Ein Kunden-Login
    ist an einen Kunden gebunden (über `users.customer_id`) und sieht
    **ausschließlich** die Maschinen, Fehlerberichte und Statistik dieses Kunden
    (serverseitiges Scoping aller Lese-Routen + REST-neutral). Keine Warnungen,
    keine Benutzer-/Kunden-/SMTP-Verwaltung und keine Schreibaktionen
    (Kommentar/Abschließen) – sonst Weiterleitung zur Startseite. Kunden-Logins
    werden pragmatisch über das bestehende Formular „Benutzer anlegen" mit der
    Rolle „Kunde" und Kundenauswahl erstellt.
  - **Kundenverwaltung (nur Admin):** Anlegen/Bearbeiten/Löschen von Kunden,
    E-Mail-Einstellungen (Intervall, Sofort-Mail), **Maschinen-Zuordnung** per
    Dropdown und Button **„Test-Mail senden"** (sendet den Sammelbericht sofort).
  - **SMTP-Konfiguration (nur Admin, `/settings/smtp`):** Host, Port, Benutzer,
    Passwort, Absender, Sicherheit (STARTTLS/SSL/keine). Das Passwort wird
    **Fernet-verschlüsselt** gespeichert (Schlüssel aus `SECRET_KEY` abgeleitet)
    und **nie** im Klartext in DB-Ausgaben, Formular oder Logs gezeigt; das
    Formular-Passwortfeld bleibt leer und überschreibt nur bei Eingabe. Fallback
    auf `SMTP_*`-Umgebungsvariablen, falls in der DB nichts hinterlegt ist. Button
    „Test-Mail senden".
  - **E-Mail-Typen:** (1) **Sofort-Fehler-Mail** – beim Upload einer neuen
    Meldung für eine Kundenmaschine mit `notify_on_error=true` (best effort; die
    Ingestion/API-Antwort wird nie beeinträchtigt). (2) **Sammelbericht (Digest)**
    – HTML-Mail pro Kunde mit Kennzahlen (Maschinen, Meldungen, offene) und
    Aufschlüsselung je Maschine (Zeit, Maschine, Fehler, Status). Enthält
    **keine** Kommentare. Versand robust über `smtplib` (STARTTLS/SSL/keine),
    fehlertolerant und ohne Geheimnisse im Log.
  - **Automatischer Versand:** Neues Kommando `python -m app.send_digests`
    (`--dry-run`, `--customer-id`) prüft fällige Kunden
    (wöchentlich ≥ 7 Tage / monatlich ≥ 28 Tage, Erstversand sofort) anhand von
    `last_digest_sent_at` und ist **idempotent** (kein Doppelversand am selben
    Tag). Dazu systemd-`oneshot`-Service + täglicher Timer in `deploy/`
    (`logwatch-digests.service`/`.timer`); alternativ eine Cron-Zeile (siehe
    README). **Kein** interner Scheduler.
  - **Abhängigkeit:** `cryptography` (Fernet) ergänzt.
- **Kommentarfunktion für Meldungen:** Jeder Fehlerbericht (Entität
  `ErrorReport`, im UI „Meldung") kann nun kommentiert werden. Auf der
  Detailseite einer Meldung (`/reports/{id}`) erscheinen alle Kommentare mit
  Autor und Zeitstempel sowie ein Eingabefeld zum Hinzufügen. Neue Tabelle
  `comments` (Fremdschlüssel auf `error_reports` und `users`, Kaskaden-Löschung).
  Web-Routen `POST /reports/{id}/comments` (anlegen) und
  `POST /comments/{id}/delete` (löschen). Leere Kommentare werden abgelehnt;
  löschen darf nur der **Autor** oder ein **Admin** (sonst Flash-Fehler bzw.
  HTTP 403 in der API). REST-API: `GET /api/v1/reports/{id}/comments`,
  `POST /api/v1/reports/{id}/comments` und `DELETE /api/v1/comments/{id}`.
- **Rollensystem (Admin / Benutzer):** Neue Spalte `role` an der Tabelle `users`
  (Werte `admin`/`user`, Standard `user`, rückwärtskompatibel per
  `ADD COLUMN IF NOT EXISTS` nachgezogen). **Admin** darf alles inkl. der
  kompletten Benutzerverwaltung (`/users`: anlegen, Passwort ändern, Rolle
  umstellen, löschen) und sieht den Nav-Punkt „Benutzer". Ein **Benutzer** sieht
  alle Seiten (Übersicht, Maschinen, Warnungen, Meldungen, Statistik) und darf
  kommentieren, aber **nicht** die Benutzerverwaltung öffnen (Weiterleitung mit
  Flash-Fehler bzw. HTTP 403 in der API). Zentrale, wiederverwendbare
  Absicherung `require_admin` (Web über Session-User, API über Token-User).
  Die Benutzeranlage erlaubt die Rollenwahl (Dropdown, Standard „Benutzer"),
  die Benutzertabelle zeigt die Rolle und ein Inline-Formular zum Umstellen.
  Safeguard: der **letzte verbleibende Admin** kann weder herabgestuft noch
  gelöscht werden. Bestehende Konten wurden bei der Migration zu Admins
  befördert (Aussperr-Schutz). `GET /api/v1/me` liefert jetzt zusätzlich `role`.
- **App-/REST-API (`/api/v1`, JSON)** als Backend für eine mobile App
  (`app/api.py`, `app/api_auth.py`). Getrennt vom Session-basierten Web-UI und
  **token-authentifiziert**: `POST /api/v1/auth/login` prüft Benutzername/Passwort
  gegen die bestehende Benutzer-Tabelle und liefert einen signierten Bearer-Token
  (`itsdangerous`/`SECRET_KEY`, 30 Tage gültig, enthält die `user_id`). Alle
  weiteren Endpunkte verlangen `Authorization: Bearer <token>` (sonst HTTP 401
  mit deutscher Meldung; der Token wird nie geloggt). Endpunkte: `GET /me`,
  `GET /overview`, `GET /machines` (+ `?q=`), `GET /machines/{id}`,
  `GET /warnings` (+ `?status=open|acknowledged`),
  `POST /warnings/{machine_id}/acknowledge` (Kopier-Warnung quittieren),
  `GET /reports` (paginierbar via `?limit=&offset=`, optional `?status=&machine_id=`)
  und `GET /reports/{id}`. Alle Antworten nutzen **Pydantic-Response-Modelle**.
- **Quittieren von Kopier-Warnungen:** Neue, rückwärtskompatible Spalten
  `copy_warning_ack_at` / `copy_warning_ack_by` an der Tabelle `machines`
  (per `ADD COLUMN IF NOT EXISTS` in `init_db.py` nachgezogen).
- **OpenAPI/Swagger aktiviert** (`/docs`, `/redoc`, `/openapi.json`): alle
  `/api/v1`-Routen erscheinen dort mit deutschen Beschreibungen, Tags und
  Response-Modellen – als Referenz für die App-Entwicklung.
- **CORS für die App-API** (`CORSMiddleware`) mit neuer Umgebungsvariable
  `API_CORS_ORIGINS` (komma-separiert, Standard `*`), konfigurierbar in
  `settings.py`.
- **Benutzerverwaltung im UI** (`/users`): eingeloggte Admins/Mitarbeiter können
  weitere Dashboard-Konten **anlegen**, deren **Passwort ändern** und Konten
  **löschen**. Schutzregeln: Benutzernamen sind eindeutig (unabhängig von
  Groß-/Kleinschreibung), Passwörter mindestens 8 Zeichen, das eigene Konto und
  der letzte verbleibende Benutzer können nicht gelöscht werden. Neuer Nav-Punkt
  „Benutzer".
- **Versions-/Update-Hinweis (Variante 1)** (`app/version_check.py`): das
  Dashboard prüft über die GitHub-API, ob eine neuere Version veröffentlicht
  wurde, und blendet dann einen dezenten Hinweis mit Link zum Release ein. Die
  Prüfung ist robust (zeigt bei Problemen einfach nichts), wird
  zwischengespeichert (Cache, kein Abruf bei jedem Seitenaufruf) und
  unterstützt per optionalem `GITHUB_PAT` auch ein privates Repo. Über
  `UPDATE_CHECK_ENABLED=0` abschaltbar. Ein echtes Self-Update (Code ersetzen)
  ist bewusst **nicht** enthalten – ein Web-Dashboard wird durch erneutes
  Deployen (`git pull` + Dienst-Neustart) aktualisiert.
- **CI-Tests** (`.github/workflows/tests.yml`): führen die Integrationstests
  (SQLite-isoliert) bei jedem Push und Pull-Request aus.
- **Doku-Check** (`.github/workflows/docs-check.yml`): schlägt fehl, wenn Code
  geändert wurde, ohne den CHANGELOG zu pflegen.
- **Automatisierte Abhängigkeits-Pflege (Dependabot):** `.github/dependabot.yml`
  prüft wöchentlich die Python-Pakete (`requirements.txt`) und die
  GitHub-Actions und schlägt Aktualisierungen als **gesammelte Pull-Requests**
  vor. Zusammengeführt wird nichts automatisch – die Kontrolle bleibt bei dir.
  Sicherheits-Updates für bekannte Schwachstellen werden zusätzlich automatisch
  als PR eröffnet.
- **Sicherheits-Audit `Security-Audit`** (`.github/workflows/security-audit.yml`):
  prüft die Abhängigkeiten bei jedem Push/PR und wöchentlich mit `pip-audit`
  auf bekannte Sicherheitslücken.
- **Automatisierte Doku-Pflege:** Release-Skript `scripts/release.py`, das beim
  Release den Abschnitt „Unveröffentlicht" des CHANGELOG in einen neuen
  Versionsabschnitt überführt, `VERSION` setzt und (mit `--push`) Tag/Commit auslöst.

### Geändert
- Abhängigkeiten aktualisiert (Dependabot, 8 Pakete): `fastapi` (>=0.165.2),
  `uvicorn[standard]` (>=0.55.0), `sqlalchemy` (>=2.1.10), `PyMySQL` (>=1.2.4),
  `a2wsgi` (>=1.10.11), `bcrypt` (>=5.1.0), `requests` (>=2.34.2) und
  `cryptography` (>=51.0.1). Tests und Sicherheits-Audit (pip-audit) grün.

### Behoben
- **Release-Workflow „Release-Archiv" schlug beim Paketbau fehl:** Die
  Inhalts-Vorschau in `deploy/package.sh` (`tar -tzf … | head`) ließ den Schritt
  unter `set -o pipefail` mit „tar: write error" (SIGPIPE) abbrechen, sobald
  `head` die Pipe vorzeitig schloss. Das Archiv selbst wurde korrekt erzeugt;
  betroffen war nur die Protokollausgabe. Die Vorschau ist nun von `pipefail`
  entkoppelt (`|| true`), der Workflow läuft durch und hängt das Archiv ans
  Release.

### Geändert
- **Navigationsleiste (Topbar) für Smartphones responsiv:** Die obere Leiste
  quetschte auf schmalen Viewports (iPhone) alle Navigationslinks in eine
  einzige Zeile, sodass die hinteren Links (Fehlerberichte, Warnungen,
  Statistik, Kunden, Benutzer, SMTP) über den Bildschirmrand hinausliefen und
  abgeschnitten wurden. Neu: Ab ≤ 820 px bricht die Topbar um – Marke und
  Benutzerbereich (Name + „Abmelden") bleiben oben, die Navigationslinks
  rutschen in eine eigene, bei Bedarf mehrzeilige Reihe darunter. Alle Links
  bleiben sichtbar und antippbar; die Desktop-Ansicht bleibt unverändert
  einzeilig. Rein visuell (CSS-`@media`-Regel), Cache-Buster auf `?v=20261125d`
  erhöht.
- **Dashboard-weite Layout-/Responsivitäts-Überarbeitung aller Seiten:** Nicht
  nur die Admin-Formulare, sondern das **gesamte** Dashboard nutzt nun die
  verfügbare Seitenbreite und stapelt auf dem Smartphone sauber. Zwei
  wiederverwendbare, gemeinsame CSS-Muster wurden eingeführt:
  - **`.table-wrap`** – ein Wrapper um breite Datentabellen (`table.grid`), der
    auf schmalen Viewports **horizontal scrollt**, statt das Seitenlayout zu
    sprengen oder abzuschneiden. Angewendet auf Übersicht („Neueste
    Fehlerberichte"), Maschinenliste, Fehlerberichte, Warnungen und Statistik
    („Top-Maschinen").
  - **`.detail-grid`** – ein responsives 2-Spalten-Grid für die Detailseiten
    (Maschinen-Detail, Fehlerbericht-Detail): schmale Meta-/Aktionsspalte links
    (`table.kv` füllt die Spalte jetzt voll), breiter Hauptinhalt rechts
    (Hardware/Berichte bzw. Fehlerzeilen + Kommentare). Stapelt auf
    Viewports ≤ 880 px untereinander. Die **Kommentarfunktion** auf der
    Fehlerbericht-Detailseite bleibt voll funktionsfähig und gut lesbar.
  - Die KPI-Kacheln der Übersicht (`.cards`) füllen die Breite bereits per
    Auto-Fit-Grid (Desktop 4 Spalten, Smartphone 1) und blieben unverändert.
  - Rein visuell – **keine** Änderung an Feldern, Formularen, Routen oder
    Datenmodell. Das Stylesheet erhielt einen neuen Cache-Buster (`?v=20261125c`),
    damit die neue CSS garantiert frisch geladen wird.
- **Layout der Admin-Seiten überarbeitet** (`/customers`, `/users`,
  `/settings/smtp`): Die Seiten nutzten die verfügbare Breite nicht – alle
  Inhalte lagen in einer schmalen linken Spalte, die rechte Bildschirmhälfte
  blieb leer. Die Seiten verwenden jetzt ein **zweispaltiges, responsives
  CSS-Grid** (`.admin-grid`): das schmale Anlege- bzw. Status-Panel links, die
  breiten Tabellen/Formulare rechts. Auf schmalen Viewports (Smartphone, ≤ 880 px)
  stapeln sich die Spalten sauber untereinander; breite Tabellen scrollen bei
  Bedarf horizontal statt die Spalte zu sprengen. Die globale Container-Breite
  (`.content`) wurde behutsam von 1100 px auf 1280 px erhöht. Rein visuell –
  keine Änderung an Feldern, Formularen, Routen oder Datenmodell. Das Stylesheet
  erhielt zur Cache-Umgehung einen Versions-Parameter.
- Abhängigkeiten aktualisiert (Dependabot): u. a. `fastapi` (>=0.163.1),
  `uvicorn` (>=0.54.0), `sqlalchemy` (>=2.1.9), `psycopg` (>=3.3.9),
  `bcrypt` (>=5.0.0), `python-multipart` (>=0.0.34), `itsdangerous` (>=2.2.0),
  `jinja2` (>=3.1.6) und `python-dotenv` (>=1.2.4). Tests und Sicherheits-Audit grün.

## [0.1.0] – 2026-11-19
### Hinzugefügt
- Interner Login (Session-Cookie, bcrypt) – nur Admin-/Mitarbeiter-Konten,
  die alle Maschinen sehen; kein Kunden-Self-Service.
- Upload-API `POST /api/v1/reports` (Token-geschützt, ohne Login) zum
  Entgegennehmen von Fehlerberichten samt Logdatei; Healthcheck `/healthz`.
- Maschinenübersicht mit Firma, Zeitpunkten sowie offenen/gesamten Fehlern.
- Fehler-Historie global und je Maschine, Detailansicht mit Fehlerzeilen und
  **Logdatei-Download**.
- Status-System pro Fehlerbericht: **Abschließen / Wieder öffnen**
  (speichert Zeitpunkt und Benutzer); Filter nach Status, Maschine, Firma.
- **Kopier-Erkennung**: Treten für eine Maschinen-ID zwei oder mehr
  unterschiedliche Hardware-IDs auf, erscheint eine Warnung an der Maschine
  sowie auf einer eigenen Warnungs-Seite (mit allen Hardware-IDs/Zeitpunkten).
- **Statistik/Auswertungen**: Kennzahlen und Chart.js-Diagramm „Fehler pro Tag“.
- Deployment: systemd-Unit + nginx-vhost (unter `deploy/`), idempotentes
  DB-Init (`init_db.py`), `.env.example`.

### Hinweise
- „Laufzeiten/Uptime“ sind noch nicht umgesetzt; das Datenmodell erfasst bereits
  die nötigen Zeitstempel, damit das später ohne Schemabruch ergänzbar ist.

[Unveröffentlicht]: https://github.com/Obi811/Logwatch-Dashboard/compare/v0.4.0...HEAD
[0.4.0]: https://github.com/Obi811/Logwatch-Dashboard/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/Obi811/Logwatch-Dashboard/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/Obi811/Logwatch-Dashboard/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Obi811/Logwatch-Dashboard/releases/tag/v0.1.0
