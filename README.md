# LogWatch Dashboard

Zentrales, gehostetes Web-Dashboard für die LogWatch-Clients. Die Windows-Clients
überwachen Logdateien, erkennen Fehler und senden – zusätzlich zum E-Mail-Versand –
einen Fehlerbericht an dieses Dashboard. Mitarbeiter/Admins sehen hier alle Maschinen,
die Fehler-Historie, mögliche Raubkopien und Auswertungen.

## Zweck & Funktionsumfang

- **Interner Login** (Session-Cookie): Admin-/Mitarbeiter-Konten, die **alle**
  Maschinen sehen. Firma/Kunde wird je Maschine gespeichert (für
  Gruppierung/Filter). Zusätzlich gibt es ein optionales **Kunden-Login**
  (Rolle `kunde`), das **nur** die Maschinen des eigenen Kunden sieht.
- **Rollensystem (Admin / Benutzer / Kunde)**: jedes Konto hat eine Rolle
  (`admin`, `user` oder `kunde`, Standard `user`). **Admins** dürfen alles
  inklusive der Benutzer-, Kunden- und SMTP-Verwaltung; **Benutzer** sehen alle
  Seiten (Übersicht, Maschinen, Warnungen, Meldungen, Statistik) und dürfen
  kommentieren, aber **nicht** die Verwaltungsseiten öffnen; ein **Kunde** sieht
  ausschließlich die Daten des ihm zugeordneten Kunden (eigene Maschinen,
  Meldungen, Statistik) und darf nichts schreiben. Details siehe Abschnitt
  „Rollen & Rechte".
- **Kundenverwaltung** (`/customers`, nur Admins): Kunden anlegen/bearbeiten/
  löschen, E-Mail-Einstellungen (Benachrichtigungs-Intervall, Sofort-Mail bei
  Fehler), Maschinen einem Kunden zuordnen und Test-Mail versenden. Details
  siehe Abschnitt „Kundenverwaltung".
- **E-Mail-Versand (SMTP)**: Sofort-Benachrichtigung bei neuen Fehlern einer
  Kundenmaschine sowie wöchentliche/monatliche Sammelberichte (HTML-Digest) je
  Kunde. SMTP-Zugang wird im UI konfiguriert (Passwort verschlüsselt). Details
  siehe Abschnitte „E-Mail-Versand (SMTP)" und „Automatischer Versand / Cronjob".
- **Benutzerverwaltung** (`/users`, nur Admins): Admins können weitere
  Dashboard-Benutzer anlegen (inkl. Rollenwahl), deren Passwort ändern, die Rolle
  umstellen und Konten löschen. Benutzernamen sind eindeutig, Passwörter
  mindestens 8 Zeichen; das eigene Konto, der letzte verbleibende Benutzer und
  der letzte verbleibende Admin sind geschützt (letzterer kann weder gelöscht
  noch herabgestuft werden).
- **Kommentare an Meldungen**: jeder Fehlerbericht (im UI „Meldung") kann auf der
  Detailseite kommentiert werden. Kommentare erscheinen mit Autor und Zeitstempel;
  löschen darf nur der Autor oder ein Admin. Auch über die REST-API verfügbar.
- **Versions-/Update-Hinweis**: das Dashboard prüft über die GitHub-API, ob eine
  neuere Version veröffentlicht wurde, und zeigt dann einen dezenten Hinweis mit
  Link zum Release. Kein automatisches Self-Update – aktualisiert wird durch
  erneutes Deployen (`git pull` + Dienst-Neustart). Details siehe unten.
- **Upload-API** für die Clients (Token-geschützt, **ohne** Login).
- **Maschinenübersicht** mit Firma, Zeitpunkten, offenen/gesamten Fehlern.
- **Kopier-Erkennung**: Meldet dieselbe Maschinen-ID unterschiedliche Hardware-IDs
  (≥ 2 verschiedene), erscheint eine prominente Warnung – an der Maschine und auf
  einer eigenen Warnungs-Seite, inkl. beteiligter Hardware-IDs + Zeitpunkte.
- **Fehler-Historie**: global und je Maschine, mit Detailansicht (vollständige
  Fehlerzeilen), **Logdatei-Download**, **Abschließen/Wieder öffnen** (speichert
  Zeit + Benutzer), Filter nach Status und Maschine/Firma.
- **Auswertungen/Statistiken**: Kennzahlen + Diagramm „Fehler pro Tag“ (Chart.js).
- **Laufzeiten/Betriebszeiten** sind bewusst noch **nicht** umgesetzt. Das
  Datenmodell erfasst aber bereits Zeitstempel (`first_seen`/`last_seen`,
  `received_at`), sodass eine Heartbeat-/Laufzeit-Auswertung später ohne
  Schemabruch ergänzt werden kann (z.B. eigene Tabelle `heartbeats`).

## Architektur

- **FastAPI** + **Uvicorn**, serverseitig gerendert mit **Jinja2** (keine SPA).
- **Datenbank-agnostisch (eine Hauptversion):** **SQLAlchemy 2.0** läuft wahlweise
  auf **PostgreSQL** (Treiber **psycopg v3**, VM-Installation) oder
  **MariaDB/MySQL** (Treiber **PyMySQL**, cPanel/Shared Hosting wie Host Europe).
  Die Datenbank wird allein über `DATABASE_URL` gewählt; das Datenmodell ist
  dialektneutral. Connection-Pool mit max. 10 gleichzeitigen Verbindungen; auf
  PostgreSQL zusätzlich serverseitiges `statement_timeout = 5s` (passend zu den
  Limits der gehosteten DB: max. 25 Verbindungen, 5s Query-Timeout).
- **Zwei Betriebsarten aus demselben Code:** per **Uvicorn/ASGI** (VM, systemd +
  nginx) oder per **Phusion Passenger/WSGI** über `passenger_wsgi.py`
  (ASGI→WSGI via `a2wsgi`, für cPanel „Setup Python App"). Siehe
  [`deploy/cpanel/README.md`](deploy/cpanel/README.md).
- **bcrypt** für Passwort-Hashes, **Starlette SessionMiddleware** (signierte Cookies)
  für den Login.
- Hochgeladene Logdateien liegen unter `data/uploads/` (nicht im Git).

### Datenmodell (`app/models.py`)

- `users` – interne Dashboard-Benutzer, mit `role` (`admin`/`user`/`kunde`) und
  optionalem `customer_id` (nur bei Rolle `kunde` gesetzt – bindet das Login an
  einen Kunden).
- `machines` – eine Maschine je `machine_id` (PK), mit `company`, `first_seen`,
  `last_seen`, `notes`, `teamviewer_id` (TeamViewer-/QuickConnect-ID der Maschine,
  admin-pflegbar bzw. optional vom Client gemeldet) und optionalem `customer_id`
  (Zuordnung zu einem Kunden; `NULL` = „intern", ohne Kunde).
- `customers` – Kunden/Empfänger für Benachrichtigungen: `name` (Firma) und
  `email` (beide Pflicht), `contact` (Ansprechpartner), `note`,
  `notify_on_error` (Sofort-Mail an/aus), `digest_interval`
  (`none`/`weekly`/`monthly`), `last_digest_sent_at`, `created_at`.
- `smtp_settings` – eine Zeile mit dem SMTP-Zugang: `host`, `port`, `username`,
  `password_enc` (**Fernet-verschlüsselt**), `from_email`, `from_name`,
  `security` (`starttls`/`ssl`/`none`).
- `hardware_fingerprints` – je `(machine_id, hardware_id)` eindeutig; Basis der
  Kopier-Erkennung; speichert zusätzlich `teamviewer_id`, `hostname`, Zeitstempel.
- `error_reports` – einzelne Fehlerberichte mit `status` (`offen`/`abgeschlossen`),
  `closed_at`/`closed_by`/`note`, `timestamp` (Fehler) + `received_at` (Eingang),
  `error_lines`, `error_count`, `log_filename`/`log_path`.
- `comments` – Kommentare an einem Fehlerbericht; Fremdschlüssel auf
  `error_reports` und `users` (Kaskaden-Löschung), mit `body` und `created_at`.
- `error_codes` – admin-pflegbarer Fehlercode-Katalog: `code` (Format
  `S-FFFF-N`, eindeutig), zerlegte Segmente `severity`/`facility`/`index`,
  `text` (Beschreibung), `facility_name`, `notify` (Dashboard benachrichtigt bei
  diesem Fehler – Standard aus), `active`, `created_at`. Wird aus
  `data/error_codes_seed.json` befüllt (idempotent, siehe `init_db.py`).

## Rollen & Rechte

Jeder Dashboard-Benutzer hat eine Rolle (Spalte `role`):

- **Admin** – voller Zugriff, inklusive der Benutzerverwaltung unter `/users`
  (Konten anlegen inkl. Rollenwahl, Passwort ändern, Rolle umstellen, löschen)
  und dem Nav-Punkt „Benutzer".
- **Benutzer** – sieht alle Auswertungs-Seiten (Übersicht, Maschinen, Warnungen,
  Meldungen, Statistik) und darf Meldungen kommentieren, hat aber **keinen**
  Zugriff auf die Verwaltungsseiten (Benutzer/Kunden/SMTP; Weiterleitung mit
  Flash-Fehler im Web, HTTP 403 in der API) und sieht deren Nav-Punkte nicht.
- **Kunde** – an genau einen Kunden gebunden (`users.customer_id`) und sieht
  **ausschließlich** die diesem Kunden zugeordneten Maschinen samt deren
  Meldungen und Statistik (serverseitiges Scoping aller Lese-Routen). Keine
  Warnungen-Seite, keine Benutzer-/Kunden-/SMTP-Verwaltung und **keine**
  Schreibaktionen (Kommentieren, Abschließen/Wieder öffnen) – sonst
  Weiterleitung zur Startseite mit Flash-Fehler. Ruft ein Kunde eine fremde
  Maschine/Meldung direkt auf, erhält er HTTP 404. Kunden-Logins werden
  pragmatisch über das bestehende Formular „Benutzer anlegen" (`/users`) mit der
  Rolle „Kunde" und Kundenauswahl erstellt. Kunden **ohne** Login (reine
  E-Mail-Empfänger) werden nur als Kunden-Datensatz unter `/customers` angelegt.

Die Rollenprüfung ist in der wiederverwendbaren Abhängigkeit `require_admin`
gebündelt (Web-Variante über den Session-User, API-Variante über den
Token-User). Standardrolle neuer Konten ist „Benutzer". Der **letzte
verbleibende Admin** kann weder herabgestuft noch gelöscht werden, damit das
System nie ohne Admin bleibt. Bei der Migration auf das Rollensystem wurden
bestehende Konten zu Admins befördert (Aussperr-Schutz).

**Kommentare:** Jede Meldung (`error_reports`) kann auf ihrer Detailseite
kommentiert werden. Ein Kommentar darf nur von seinem **Autor** oder einem
**Admin** gelöscht werden; leere Kommentare werden abgelehnt.

## Kundenverwaltung

Unter `/customers` (nur Admins; Nav-Punkt „Kunden") werden **Kunden** verwaltet.
Ein Kunde bündelt Maschinen und ist Empfänger der E-Mail-Benachrichtigungen:

- **Anlegen/Bearbeiten/Löschen:** Pflichtfelder sind **Firma/Name** und
  **E-Mail**; optional Ansprechpartner und Notiz. Je Kunde lässt sich einstellen,
  ob bei neuen Fehlern eine **Sofort-Mail** verschickt wird (`notify_on_error`)
  und in welchem **Intervall** ein Sammelbericht kommt (keiner / wöchentlich /
  monatlich). Beim Löschen eines Kunden bleiben seine Maschinen erhalten und
  fallen auf „intern" (ohne Kunde) zurück.
- **Vollständig löschen (DSGVO, Art. 17):** Zusätzlich zum normalen „Löschen"
  gibt es den getrennten Button **„Vollständig löschen"**. Er entfernt den Kunden
  **mitsamt** seinen Maschinen und deren Fehlerberichten, Kommentaren,
  Hardware-Fingerprints und den Logdateien auf der Platte – gedacht als bewusste
  Umsetzung des „Rechts auf Löschung". Diese Aktion ist unwiderruflich und durch
  eine deutliche Sicherheitsabfrage geschützt. Kunden-Login-Konten werden dabei
  nur entkoppelt (nicht gelöscht) und können separat unter `/users` entfernt
  werden. Das normale „Löschen" (Maschinen bleiben als „intern" erhalten) bleibt
  der Standard.
- **Maschinen zuordnen:** Jede Maschine kann genau einem Kunden zugeordnet werden
  (Dropdown). Maschinen ohne Zuordnung gelten als **intern** und lösen keine
  Kundenmails aus.
- **Kundensuche (Techniker):** Über das Suchfeld (`?q=`) oben in der Kundenliste
  lassen sich Kunden per Teilstring über **Name, E-Mail und Ansprechpartner**
  filtern (case-insensitive) – gedacht für Techniker, die schnell einen Kunden
  finden müssen.
- **Kunden-Detailseite (`GET /customers/{id}`, nur Admin):** Ein Klick auf den
  Kundennamen (oder die Maschinenzahl) öffnet eine Übersicht mit den Stammdaten
  des Kunden und **allen seinen Maschinen** – jeweils mit TeamViewer-ID und Link
  zur jeweiligen Maschinen-Detailseite. So gelangt ein Techniker vom Kunden
  direkt zu dessen Maschinen.
- **Test-Mail:** Button „Test-Mail senden" verschickt den aktuellen
  Sammelbericht des Kunden sofort (nützlich zum Prüfen von Vorlage und
  SMTP-Zugang).
- **Kunden-Login (optional):** Soll ein Kunde sich selbst einloggen, legt ein
  Admin unter `/users` einen Benutzer mit Rolle **„Kunde"** an und wählt den
  Kunden aus. Dieser sieht dann nur die Daten seiner Maschinen (siehe „Rollen &
  Rechte"). Kunden, die sich **nicht** einloggen, brauchen nur den
  Kunden-Datensatz (reine E-Mail-Empfänger).
- **Datenexport (DSGVO, Art. 15/20):** Über die Links **„Export JSON"** und
  **„Export CSV"** lassen sich alle zu einem Kunden gespeicherten Daten
  herunterladen – für eine Betroffenenauskunft bzw. Datenportabilität. Der
  JSON-Export (`GET /customers/{id}/export`) enthält die Stammdaten des Kunden,
  verknüpfte Login-Konten (Benutzername/Rolle, **ohne** Passwort-Hashes), alle
  zugeordneten Maschinen inkl. deren Fehlerberichten, Kommentaren und
  Hardware-Fingerprints. Der CSV-Export (`GET /customers/{id}/export.csv`) liefert
  eine flache Liste der Fehlerberichte. Zusätzlich gibt es den maschinenbezogenen
  Export `GET /machines/{id}/export` (JSON). Alle Export-Endpunkte sind
  Admin-geschützt.

> **Oberfläche:** Das **gesamte** Dashboard nutzt die verfügbare Seitenbreite
> und ist durchgängig responsiv. Die Admin-Seiten (`/customers`, `/users`,
> `/settings/smtp`) verwenden ein **zweispaltiges Layout** (`.admin-grid`) –
> schmales Anlege-/Status-Panel links, breite Tabellen/Formulare rechts. Die
> Detailseiten (Maschinen-/Fehlerbericht-Detail) nutzen analog ein 2-spaltiges
> `.detail-grid` (Meta/Aktionen links, Hauptinhalt rechts). Breite Datentabellen
> (Übersicht, Maschinen, Fehlerberichte, Warnungen, Statistik) stecken in einem
> `.table-wrap`, der auf schmalen Viewports horizontal scrollt, statt das Layout
> zu sprengen. Auf dem Smartphone stapeln sich alle Spalten sauber untereinander.
> Auch die **obere Navigationsleiste (Topbar)** ist responsiv: Ab ≤ 820 px
> bricht sie um – Marke und Benutzerbereich bleiben oben, die Navigationslinks
> rutschen in eine eigene, mehrzeilige Reihe darunter, statt über den
> Bildschirmrand hinaus abgeschnitten zu werden.

## Fehlercode-Katalog

Alle bekannten Maschinen-Fehlercodes (Format `S-FFFF-N`: Schweregrad – Facility –
Index) sind zentral im Dashboard hinterlegt und **vom Admin pflegbar** unter
`/error-codes` (Nav-Punkt „Fehlercodes", nur Admins). Pro Code steuert das Flag
**`notify`**, ob das Dashboard bei genau diesem Fehler benachrichtigt/reagiert.

- **Liste** mit **Suche** (Code oder Text), **Filter** (Schweregrad; Benachrichtigung
  an/aus) und **Pagination** (50 pro Seite).
- Je Code: Inline-**Umschalter** für die Benachrichtigung sowie **Anlegen**,
  **Bearbeiten** (Text, Facility-Name, `notify`, `active`) und **Löschen**.
- **Seed:** Der Katalog wird aus `data/error_codes_seed.json` (2343 Codes)
  **idempotent** über `init_db.py` befüllt. Es werden nur fehlende Codes angelegt –
  **bestehende `notify`-Einstellungen bleiben beim erneuten Seed erhalten**, sodass
  Admin-Änderungen nicht überschrieben werden.

**Zusammenspiel mit der Sofort-Benachrichtigung** (siehe unten): Beim Upload eines
Berichts werden aus den Roh-Fehlerzeilen (`error_lines`) Code-Token `S-FFFF-N`
extrahiert und gegen den Katalog geprüft:

1. Mindestens ein bekannter Code mit `notify=True` → **senden**.
2. Ausschließlich bekannte Codes mit `notify=False` → **zentral unterdrücken**
   (auch wenn der Kunde `notify_on_error=True` hätte).
3. **Keine** bekannten Codes (reiner Freitext) → **bisheriges Verhalten**, d.h.
   allein das Kunden-Flag `notify_on_error` entscheidet (rückwärtskompatibel).

Das Kunden-Flag `notify_on_error` bleibt in allen Fällen zusätzliche Bedingung. So
läuft die Fehlererkennung zentral im Dashboard – der Windows-Client muss nur noch
übertragen und könnte seine eigene Erkennung künftig abschalten.

## E-Mail-Versand (SMTP)

Das Dashboard verschickt zwei Arten von E-Mails (HTML, deutsch):

1. **Sofort-Fehler-Mail** – sobald der Windows-Client eine neue Meldung für eine
   Maschine hochlädt, die einem Kunden mit aktivem `notify_on_error` zugeordnet
   ist, geht eine sofortige Benachrichtigung an die Kunden-E-Mail. Der Versand
   ist **best effort**: schlägt er fehl (oder ist kein SMTP konfiguriert),
   beeinträchtigt das die Upload-Verarbeitung/API-Antwort nie.
2. **Sammelbericht (Digest)** – pro Kunde eine HTML-Mail mit Kennzahlen
   (überwachte Maschinen, Meldungen im Zeitraum, davon offen) und einer
   Aufschlüsselung je Maschine (Zeit, Maschine, Fehleranzahl, Status). Enthält
   **keine** Kommentare.

**SMTP-Konfiguration** erfolgt unter `/settings/smtp` (nur Admins; Nav-Punkt
„SMTP"): Host, Port, Benutzer, Passwort, Absenderadresse/-name und Sicherheit
(**STARTTLS**, **SSL/TLS** oder **keine**). Das Passwort wird **Fernet-
verschlüsselt** gespeichert (Schlüssel aus `SECRET_KEY` abgeleitet) und **nie**
im Klartext ausgegeben – das Passwortfeld im Formular bleibt leer und
überschreibt nur bei Eingabe. Ist in der DB kein Host hinterlegt, greift ein
Fallback auf die `SMTP_*`-Umgebungsvariablen (siehe Env-Tabelle). Über „Test-Mail
senden" lässt sich die Konfiguration prüfen.

## Automatischer Versand / Cronjob

Die Sammelberichte verschickt das Kommando `python -m app.send_digests`. Es
ermittelt fällige Kunden anhand von `digest_interval` und `last_digest_sent_at`
(**wöchentlich** ≥ 7 Tage, **monatlich** ≥ 28 Tage seit letztem Versand;
Erstversand sofort) und ist **idempotent** – ein zweiter Lauf am selben Tag
verschickt nicht erneut. Optionen: `--dry-run` (nichts senden, nur anzeigen) und
`--customer-id <ID>` (nur ein Kunde).

**Variante A – systemd-Timer (auf diesem Server, empfohlen):** Die Units liegen
in `deploy/` und werden wie der Dienst per Symlink eingebunden:

```bash
sudo ln -sf $PWD/deploy/logwatch-digests.service /etc/systemd/system/logwatch-digests.service
sudo ln -sf $PWD/deploy/logwatch-digests.timer   /etc/systemd/system/logwatch-digests.timer
sudo systemctl daemon-reload && sudo systemctl enable --now logwatch-digests.timer
systemctl list-timers | grep logwatch        # nächste Fälligkeit prüfen
journalctl -u logwatch-digests.service -n 50  # letzten Lauf ansehen
```

Der Timer läuft täglich um 06:00 Uhr (`Persistent=true` holt verpasste Läufe nach
einem Neustart nach). Das eigentliche Intervall (wöchentlich/monatlich) steuert
das Skript selbst je Kunde – der Timer darf ruhig täglich laufen.

**Variante B – Cron (z.B. auf einem klassischen Webspace):**

```cron
0 6 * * * cd /pfad/zum/logwatch-dashboard && /pfad/zum/logwatch-dashboard/venv/bin/python -m app.send_digests >> logs/digests.log 2>&1
```

## Automatische Löschung alter Fehlerberichte (DSGVO)

Zur Umsetzung des Löschkonzepts (`dsgvo/loeschkonzept.md`, Art. 5/17 DSGVO)
können Fehlerberichte nach einer **Aufbewahrungsfrist** automatisch gelöscht
werden. Gesteuert wird das über die Umgebungsvariable
`ERROR_REPORT_RETENTION_DAYS`:

- **`0` (Standard)** = unbegrenzt / deaktiviert – es wird **nichts** gelöscht
  (bisheriges Verhalten).
- **> 0** = Fehlerberichte, deren Eingang (`received_at`) älter als die Frist ist,
  werden gelöscht – inklusive der zugehörigen **Logdatei** auf der Platte und der
  verknüpften **Kommentare**.

Das Kommando (idempotent, gefahrlos mehrfach ausführbar):

```bash
python -m app.purge_reports            # nutzt ERROR_REPORT_RETENTION_DAYS
python -m app.purge_reports --dry-run  # nur anzeigen, nichts löschen
python -m app.purge_reports --days 365 # Frist für diesen Lauf überschreiben
```

**Variante A – systemd-Timer (auf diesem Server, empfohlen):**

```bash
sudo ln -sf $PWD/deploy/logwatch-retention.service /etc/systemd/system/logwatch-retention.service
sudo ln -sf $PWD/deploy/logwatch-retention.timer   /etc/systemd/system/logwatch-retention.timer
sudo systemctl daemon-reload && sudo systemctl enable --now logwatch-retention.timer
systemctl list-timers | grep logwatch            # nächste Fälligkeit prüfen
journalctl -u logwatch-retention.service -n 50   # letzten Lauf ansehen
```

Der Timer läuft täglich um 03:30 Uhr; gelöscht wird nur, wenn
`ERROR_REPORT_RETENTION_DAYS > 0` gesetzt ist.

**Variante B – Cron (z.B. auf einem klassischen Webspace):**

```cron
30 3 * * * cd /pfad/zum/logwatch-dashboard && /pfad/zum/logwatch-dashboard/venv/bin/python -m app.purge_reports >> logs/retention.log 2>&1
```

## Daten-Anonymisierung (DSGVO)

Zur **Datenminimierung** (Art. 5 DSGVO) lassen sich identifizierende Angaben in
Fehlerberichten entschärfen – **anonymisieren** (unwiederbringlich ersetzen:
Windows-Benutzernamen/-Pfade, IP-Adressen, E-Mail-Adressen im Freitext) bzw.
**pseudonymisieren** (deterministisches, gesalzenes Kürzel: Hostnamen, optional
Hardware-/TeamViewer-IDs). Die Logik liegt in `app/anonymize.py`.

**Beim Import (optional, Standard aus):** Ist `ANONYMIZE_ON_IMPORT=1` gesetzt,
werden eingehende Fehlerzeilen bereinigt und Hostnamen pseudonymisiert, bevor sie
gespeichert werden. Standard `0` → das bisherige Verhalten (Rohdaten) bleibt
unverändert. Hardware-/TeamViewer-IDs bleiben unberührt, da sie für die
Kopier-Erkennung benötigt werden.

**Nachträglich (bestehende Daten):** Das Kommando bereinigt bereits gespeicherte
Berichte und Fingerprints:

```bash
python -m app.anonymize_reports --dry-run          # nur anzeigen, was geändert würde
python -m app.anonymize_reports                     # Fehlerzeilen bereinigen + Hostnamen pseudonymisieren
python -m app.anonymize_reports --pseudonymize-hardware  # zusätzlich Hardware-/TeamViewer-IDs
```

Als Salz dient der `SECRET_KEY`, damit Pseudonyme stabil, aber ohne Kenntnis des
Schlüssels nicht rückführbar sind.

## Login-Härtung (Sicherheit)

Zur **Sicherheit der Verarbeitung** (Art. 32 DSGVO) ist der Login gegen
automatisiertes Durchprobieren (Brute-Force) abgesichert. Die Logik liegt in
`app/login_guard.py` und ist vollständig über Umgebungsvariablen konfigurierbar –
die bestehende Authentifizierung bleibt unverändert.

- **Rate-Limiting / Sperre:** Nach `LOGIN_MAX_ATTEMPTS` Fehlversuchen (Standard
  `5`, gezählt je Kombination aus Client-IP und Benutzername) wird der Login für
  `LOGIN_LOCKOUT_SECONDS` (Standard `300` Sekunden) gesperrt. Während der Sperre
  antwortet `/login` mit HTTP `429` und einem `Retry-After`-Header; ein
  erfolgreicher Login setzt den Zähler zurück. Mit `LOGIN_MAX_ATTEMPTS=0` lässt
  sich die Sperre vollständig deaktivieren (bisheriges Verhalten). Der Zähler wird
  prozessintern gehalten – für ein Mehr-Worker-/Mehr-Instanz-Setup wäre ein
  geteilter Speicher (z.B. Redis) zu ergänzen.
- **SameSite-Cookie:** Das Session-Cookie erhält über `SESSION_COOKIE_SAMESITE`
  (Standard `lax`, erlaubt `lax`/`strict`/`none`) ein `SameSite`-Attribut zur
  Abschwächung von CSRF. `none` ergibt nur zusammen mit `SESSION_COOKIE_SECURE=1`
  (HTTPS) Sinn.
- **Audit-Log (optional):** Ist `LOGIN_AUDIT_LOG` auf einen Dateipfad gesetzt,
  werden erfolgreiche und fehlgeschlagene Anmeldungen (Benutzername, IP, Grund)
  zusätzlich in diese Datei protokolliert. Leer (Standard) = nur Standard-Logger.

## Projektstruktur

```
logwatch-dashboard/
├─ app/
│  ├─ main.py            # FastAPI-App, Web-Routen, Upload-API, Kommentare, Kunden/SMTP
│  ├─ api.py             # REST-API (/api/v1): App-Backend + Kommentar-Endpunkte
│  ├─ api_auth.py        # Token-Auth + require_admin (API)
│  ├─ settings.py        # Einstellungen aus .env (inkl. SMTP_*-Fallback)
│  ├─ db.py              # Engine + Connection-Pool + Session
│  ├─ models.py          # SQLAlchemy-Datenmodell (users.role, comments, customers, smtp_settings)
│  ├─ auth.py            # bcrypt + Session-Helfer
│  ├─ crypto.py          # Fernet-Ver-/Entschlüsselung (SMTP-Passwort)
│  ├─ mailer.py          # SMTP-Versand + HTML-Vorlagen (Digest/Fehler)
│  ├─ send_digests.py    # Kommando für fällige Sammelberichte (Cron/Timer)
│  ├─ version_check.py   # Update-Hinweis (GitHub-Release-Prüfung, gecacht)
│  ├─ templates/         # Jinja2-Templates (deutsch)
│  └─ static/style.css
├─ passenger_wsgi.py     # Passenger/WSGI-Einstiegspunkt (cPanel; ASGI→WSGI via a2wsgi)
├─ deploy/               # Deploypaket (Installer, Packaging, Vorlagen, Guide)
│  ├─ install.sh                   # idempotenter Installer/Updater (VM)
│  ├─ package.sh                   # baut dist/logwatch-dashboard-<version>.tar.gz
│  ├─ .env.example                 # Vorlage aller Env-Variablen (VM/PostgreSQL)
│  ├─ README.md                    # deutsche Deployment-Anleitung (VM)
│  ├─ logwatch-dashboard.service   # systemd-Unit (Web-Dienst)
│  ├─ logwatch-dash.conf           # nginx-vhost
│  ├─ logwatch-digests.service     # systemd-oneshot (Sammelbericht-Versand)
│  ├─ logwatch-digests.timer       # systemd-Timer (täglich)
│  └─ cpanel/                      # cPanel/Shared-Hosting (MariaDB + Passenger)
│     ├─ README.md                 # deutsche Schritt-für-Schritt-Anleitung (cPanel)
│     ├─ .env.example              # Vorlage (MySQL-DATABASE_URL, ALLOWED_HOSTS, …)
│     └─ run_digests.sh            # Cron-Wrapper für den Digest-Versand
├─ init_db.py            # idempotentes Schema-Init + Seed-Admin + Migrationen
├─ tests/test_dashboard.py         # Web-UI-Tests (inkl. Kommentare + Rollen)
├─ tests/test_api.py               # REST-API-Tests (inkl. Kommentare + role)
├─ tests/test_customers.py         # Kunden/SMTP/Mail/Scoping-Tests (SMTP gemockt)
├─ requirements.txt
├─ .env.example
└─ .gitignore
```

## Umgebungsvariablen (`.env`)

Siehe `.env.example`. Die echte `.env` wird **nicht** eingecheckt.

| Variable | Beschreibung |
|---|---|
| `DATABASE_URL` | DB-URL. **PostgreSQL** (VM): `postgresql://user:pass@host:5432/db` (wird auf `postgresql+psycopg://` normalisiert). **MariaDB/MySQL** (cPanel): `mysql://user:pass@localhost:3306/db` (wird auf `mysql+pymysql://` normalisiert, `charset=utf8mb4` wird automatisch ergänzt). |
| `ADMIN_USER` | Benutzername des Seed-Admins (Standard `admin`). |
| `ADMIN_PASSWORD` | Passwort des Seed-Admins. Wird nur beim ersten Init genutzt (wenn noch kein Benutzer existiert). |
| `UPLOAD_TOKEN` | Shared Secret für die Upload-API. Muss im Client identisch eingetragen werden. |
| `SECRET_KEY` | Schlüssel zum Signieren der Session-Cookies (lang & zufällig). |
| `PUBLIC_HOST` | (optional) öffentlicher Host, nur für Links/Logs. |
| `ALLOWED_HOSTS` | (optional) Erlaubte Host-Header (Schutz gegen Host-Header-Spoofing), komma-separiert. Standard `*` (alle). Produktiv eng setzen, z.B. `logwatch.obitron.de,www.logwatch.obitron.de`. |
| `SESSION_COOKIE_SECURE` | (optional) Session-Cookie nur über HTTPS senden (`1`/`0`, Standard `0`). Hinter HTTPS (cPanel/Produktiv) auf `1` setzen. HTTPS wird über die Proxy-Header (`X-Forwarded-Proto`) erkannt. |
| `SESSION_COOKIE_SAMESITE` | (optional) `SameSite`-Attribut des Session-Cookies (`lax` (Standard), `strict`, `none`) zur CSRF-Abschwächung. Ungültige Werte fallen auf `lax` zurück. `none` erfordert zusätzlich `SESSION_COOKIE_SECURE=1`. Siehe Abschnitt „Login-Härtung (Sicherheit)". |
| `LOGIN_MAX_ATTEMPTS` | (optional) Max. Login-Fehlversuche je Client-IP + Benutzername vor der Sperre. Standard `5`. `0` = **deaktiviert** (bisheriges Verhalten, keine Sperre). |
| `LOGIN_LOCKOUT_SECONDS` | (optional) Sperrdauer in Sekunden nach Erreichen von `LOGIN_MAX_ATTEMPTS`. Standard `300`. |
| `LOGIN_AUDIT_LOG` | (optional) Dateipfad für ein einfaches Login-Audit-Log (erfolgreiche/fehlgeschlagene Anmeldungen). Leer (Standard) = nur Standard-Logger, keine separate Datei. |
| `UPLOAD_DIR` | (optional) Verzeichnis für Logdateien (Standard `data/uploads`). |
| `ERROR_REPORT_RETENTION_DAYS` | (optional) Aufbewahrungsfrist für Fehlerberichte in Tagen (DSGVO-Löschkonzept). Standard `0` = **unbegrenzt/deaktiviert** (es wird nichts automatisch gelöscht). Werte > 0 aktivieren die automatische Löschung von Fehlerberichten (samt Logdateien und Kommentaren), die älter als die Frist sind. Siehe Abschnitt „Automatische Löschung alter Fehlerberichte". |
| `ANONYMIZE_ON_IMPORT` | (optional) DSGVO-Datenminimierung beim Logimport. Standard `0` = **aus** (Rohdaten werden gespeichert, bisheriges Verhalten). `1`/`true` bereinigt eingehende Fehlerzeilen (Benutzernamen/Pfade, IP, E-Mail) und pseudonymisiert Hostnamen vor dem Speichern. Siehe Abschnitt „Daten-Anonymisierung". |
| `GITHUB_PAT` | (optional) GitHub-Token für den Update-Hinweis. Nur nötig, wenn das Dashboard-Repo **privat** ist. Wird nie geloggt. |
| `UPDATE_CHECK_ENABLED` | (optional) Update-Hinweis an/aus (Standard `1`). Auf `0` setzen, um die GitHub-Abfrage abzuschalten. |
| `API_CORS_ORIGINS` | (optional) Erlaubte Ursprünge (Origins) für die App-/REST-API, komma-separiert. Standard `*` (jeder Ursprung). Für den Produktivbetrieb eng setzen, z.B. `https://app.example.com,https://admin.example.com`. |
| `SMTP_HOST` | (optional) SMTP-Server als **Fallback**, falls unter `/settings/smtp` nichts hinterlegt ist. Die UI-Konfiguration (DB) hat Vorrang. |
| `SMTP_PORT` | (optional) SMTP-Port (Standard `587`). |
| `SMTP_USER` | (optional) SMTP-Benutzername. |
| `SMTP_PASSWORD` | (optional) SMTP-Passwort (nur Fallback; in der DB wird es verschlüsselt gespeichert). |
| `SMTP_FROM_EMAIL` | (optional) Absenderadresse der E-Mails. |
| `SMTP_FROM_NAME` | (optional) Absendername (Standard `LogWatch Dashboard`). |
| `SMTP_SECURITY` | (optional) Transportsicherheit: `starttls` (Standard), `ssl` oder `none`. |

## Lokale Entwicklung

```bash
cd logwatch-dashboard
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
cp .env.example .env     # Werte eintragen (DATABASE_URL, UPLOAD_TOKEN, SECRET_KEY, ADMIN_PASSWORD)
./venv/bin/python init_db.py            # Schema anlegen + Seed-Admin
./venv/bin/uvicorn app.main:app --reload --port 8070
# -> http://127.0.0.1:8070/login
```

### Tests

```bash
./venv/bin/pip install pytest httpx
./venv/bin/python -m pytest -q
```

Die Tests nutzen eine temporäre SQLite-DB und ein Test-Token; die echte DB wird
nicht berührt.

## Deployment (Abacus Supercomputer)

1. venv anlegen und Abhängigkeiten installieren (siehe oben).
2. `.env` mit echter `DATABASE_URL` (aus `LOGWATCH_DATABASE_URL`), zufälligem
   `SECRET_KEY` und `UPLOAD_TOKEN` sowie `ADMIN_PASSWORD` füllen.
3. `./venv/bin/python init_db.py` ausführen (idempotent).
4. systemd-Unit & nginx-vhost aus `deploy/` nach `/etc/systemd/system/` bzw.
   `/etc/nginx/conf.d/` **symlinken**:
   ```bash
   sudo ln -sf $PWD/deploy/logwatch-dashboard.service /etc/systemd/system/logwatch-dashboard.service
   sudo ln -sf $PWD/deploy/logwatch-dash.conf /etc/nginx/conf.d/logwatch-dash.conf
   sudo systemctl daemon-reload && sudo systemctl enable --now logwatch-dashboard
   sudo nginx -t && sudo systemctl reload nginx
   ```
5. Verifizieren:
   ```bash
   curl -s http://127.0.0.1:8070/healthz
   curl -s -H 'Host: logwatch-dash.vm.internal' http://localhost/login | grep "Interne Anmeldung"
   ```

Die App läuft auf `127.0.0.1:8070`; nginx terminiert die öffentliche HTTPS-URL und
reicht sie als Plain-HTTP weiter. Der echte Public-Host kommt über `X-Original-Host`.

### Deploypaket für eigene Server

Für die Installation auf einem **frischen Linux-Server mit SSH** (systemd + nginx
+ PostgreSQL) gibt es ein vollständiges, wiederverwendbares Paket unter
[`deploy/`](deploy/README.md):

- `deploy/install.sh` – idempotenter Installer/Updater (venv, Requirements,
  idempotente DB-Init ohne Datenverlust, systemd-Units, nginx-vhost, Healthcheck),
  konfigurierbar über `PROJECT_DIR`, `SERVICE_USER`, `APP_PORT`, `SERVER_NAME`,
  `PROXY_HOST_HEADER`.
- `deploy/package.sh` – baut ein sauberes Archiv
  `dist/logwatch-dashboard-<version>.tar.gz`.
- `deploy/.env.example` – Vorlage mit allen Env-Variablen.
- `deploy/README.md` – deutsche Schritt-für-Schritt-Anleitung.

### Deployment auf cPanel / Shared Hosting (Host Europe „WebHosting Deluxe")

Für Shared Hosting **ohne root/systemd/nginx** (nur MariaDB/MySQL, Phusion
Passenger „Setup Python App", Cron) – z.B. für `logwatch.obitron.de` – gibt es
eine eigene, ausführliche Anleitung unter
[`deploy/cpanel/README.md`](deploy/cpanel/README.md). Kurzfassung:

1. Subdomain + MariaDB-Datenbank in cPanel anlegen.
2. Dateien hochladen (Release-Archiv entpacken oder git-Clone); `passenger_wsgi.py`
   muss im Anwendungs-Root liegen.
3. In cPanel **„Setup Python App"** anlegen (Startdatei `passenger_wsgi.py`,
   Entry point `application`), `pip install -r requirements.txt`.
4. `deploy/cpanel/.env.example` → `.env` kopieren und ausfüllen (MySQL-`DATABASE_URL`,
   `ALLOWED_HOSTS`, `SESSION_COOKIE_SECURE=1`, …).
5. `python init_db.py` (Tabellen + Fehlercode-Katalog), App neu laden.
6. Digest-Mails per **Cron-Job** mit `deploy/cpanel/run_digests.sh` (ersetzt den
   systemd-Timer der VM).

Es ist **dieselbe Codebasis** wie die VM-Installation – die Datenbank wird allein
über `DATABASE_URL` gewählt (PostgreSQL ↔ MySQL).

### Releases erstellen

Das installierbare Archiv (enthält **VM- und cPanel-Dateien**) wird automatisch von
der GitHub-Action **„Release-Archiv"** (`.github/workflows/release.yml`) gebaut.
Ausgelöst wird es:

- beim **Pushen eines Tags `v*`** → ein GitHub-Release wird erstellt und das
  Archiv `logwatch-dashboard-<version>.tar.gz` angehängt;
- beim **Veröffentlichen eines Releases** über die GitHub-Oberfläche
  (`release: published`) → das Archiv wird an dieses Release angehängt;
- **manuell** über „Run workflow" (`workflow_dispatch`, optionaler `ref`) → das
  Archiv wird als Build-Artefakt hochgeladen.

Typischer Ablauf für ein Release: `python scripts/release.py X.Y.Z --push`
(überführt den Changelog-Block und setzt den Tag) – oder auf GitHub direkt ein
Release anlegen. Details in [`deploy/README.md`](deploy/README.md) und
[`deploy/cpanel/README.md`](deploy/cpanel/README.md).

**Aktuelle Version:** `v0.5.0` (TeamViewer-ID je Maschine inkl. Upload-API,
Kundensuche und Kunden-Detailseite; zuvor: Werkzeug- und Spindel-Laufzeiten,
DSGVO-Ausbau, Login-Härtung). Siehe
[`CHANGELOG.md`](CHANGELOG.md) und die
[Releases-Seite](https://github.com/Obi811/Logwatch-Dashboard/releases).

## API für Apps (REST, `/api/v1`)

Zusätzlich zum Web-UI (Session-Login) stellt das Dashboard eine **token-basierte
JSON-REST-API** bereit, die als Backend für eine mobile App dient. Sie ist
vollständig getrennt vom Web-UI; letzteres bleibt unverändert.

- **Basis-URL:** `https://logwatch-dash.abacusai.cloud/api/v1`
- **Interaktive Referenz (Swagger):** `https://logwatch-dash.abacusai.cloud/docs`
  (OpenAPI-JSON unter `/openapi.json`). Alle Endpunkte sind dort mit deutschen
  Beschreibungen, Tags und Response-Modellen dokumentiert.

### Authentifizierung (Bearer-Token)

1. **Anmelden:** `POST /api/v1/auth/login` mit JSON-Body
   `{"username": "...", "password": "..."}`. Geprüft wird gegen dieselbe
   Benutzer-Tabelle wie beim Web-Login.
2. Antwort: `{"access_token": "...", "token_type": "bearer", "expires_in": 2592000}`
   (Token signiert mit `itsdangerous`/`SECRET_KEY`, gültig **30 Tage**,
   enthält die `user_id`).
3. **Alle weiteren Aufrufe** senden den Header `Authorization: Bearer <token>`.
   Fehlt der Token oder ist er ungültig/abgelaufen, antwortet die API mit
   **HTTP 401** und einer deutschen Fehlermeldung. Der Token wird nie geloggt.

Beispiel:

```bash
# Token holen
TOKEN=$(curl -s -X POST https://logwatch-dash.abacusai.cloud/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"Obi811","password":"<passwort>"}' | jq -r .access_token)

# Geschützten Endpunkt abrufen
curl -s https://logwatch-dash.abacusai.cloud/api/v1/overview \
  -H "Authorization: Bearer $TOKEN"
```

### Endpunkte

| Methode & Pfad | Beschreibung |
|---|---|
| `POST /api/v1/auth/login` | Anmelden, liefert Bearer-Token (öffentlich). |
| `GET /api/v1/me` | Angemeldeten Benutzer (`id`, `username`, `role`) abrufen. |
| `GET /api/v1/overview` | Kennzahlen: Maschinen, offene/abgeschlossene Berichte, Kopier-Warnungen, letzte Berichte. |
| `GET /api/v1/machines` | Liste aller Maschinen (optional `?q=` Suche) inkl. Bericht-Zählern. |
| `GET /api/v1/machines/{id}` | Maschinen-Detail inkl. Hardware-Fingerprints und Berichten. |
| `GET /api/v1/warnings` | Kopier-Warnungen (optional `?status=open` / `?status=acknowledged`). |
| `POST /api/v1/warnings/{machine_id}/acknowledge` | Kopier-Warnung einer Maschine quittieren. |
| `GET /api/v1/reports` | Fehlerberichte, paginierbar (`?limit=&offset=`, optional `?status=&machine_id=`). |
| `GET /api/v1/reports/{id}` | Fehlerbericht-Detail inkl. Fehlerzeilen. |
| `GET /api/v1/reports/{id}/comments` | Kommentare einer Meldung (mit Autor + Zeitstempel). |
| `POST /api/v1/reports/{id}/comments` | Kommentar zu einer Meldung anlegen (leerer Text → 400). |
| `DELETE /api/v1/comments/{id}` | Kommentar löschen (nur Autor oder Admin, sonst 403). |

> Hinweis: `POST /api/v1/reports` ist weiterhin der **Upload-Endpunkt der
> Windows-Clients** (per `X-Upload-Token`, siehe nächster Abschnitt) – er ist von
> der App-Authentifizierung unberührt.

### CORS

Die API erlaubt den Zugriff aus einer App von einer anderen Origin. Die erlaubten
Ursprünge werden über die Umgebungsvariable `API_CORS_ORIGINS` gesteuert
(Standard `*`; siehe Tabelle oben). Für den Produktivbetrieb eng setzen.

## Upload-API-Vertrag (Client ↔ Dashboard)

Dieser Vertrag muss in Client und Dashboard identisch sein (im Client in
`logwatch/uploader.py`, im Dashboard in `app/main.py`).

```
POST {base_url}/api/v1/reports
Header:  X-Upload-Token: <UPLOAD_TOKEN>
Body:    multipart/form-data
  - Feld  "payload"  : JSON-Objekt (siehe unten)
  - Datei "logfile"  : die Logdatei (optional)
```

`payload`-JSON:

| Feld | Typ | Beschreibung |
|---|---|---|
| `machine_id` | string (Pflicht) | Vom Betreiber vergebene Maschinen-ID. |
| `company` | string | Firma/Kunde (wird an der Maschine gespeichert). |
| `hardware_id` | string | Hardware-Fingerprint (Basis der Kopier-Erkennung). |
| `teamviewer_id` | string | TeamViewer-ID (Fernwartung). Wird am Hardware-Fingerprint **und** – sofern mitgeliefert – an der Maschine (`machines.teamviewer_id`) gespeichert; leer überschreibt die Maschinen-ID nie. |
| `hostname` | string | Rechnername. |
| `timestamp` | string | ISO-8601 (UTC), Zeitpunkt des Fehlers. |
| `error_count` | int | Anzahl Fehlerzeilen. |
| `error_lines` | string[] | Die auslösenden Logzeilen. |
| `log_filename` | string | Ursprünglicher Dateiname der Logdatei. |

**Antwort:** `201 Created`,
`{"status":"ok","report_id":<int>,"copy_warning":<bool>}`.
`copy_warning=true`, sobald die Maschine ≥ 2 verschiedene Hardware-IDs gemeldet hat.

**Fehler:** `401` (Token fehlt/falsch), `400` (ungültiges payload / fehlende
`machine_id`).

Serverseitiges Verhalten: Maschine upsert (aktualisiert `last_seen`, setzt `company`
falls mitgegeben) → Hardware-Fingerprint upsert (eindeutig `machine_id+hardware_id`)
→ Logdatei unter `data/uploads/` ablegen (eindeutiger Name) → Fehlerbericht anlegen.

## Werkzeug-Laufzeiten (CNC)

Zusätzlich zu den Fehlerberichten kann der Client die **Werkzeug-Laufzeiten** einer
Maschine übertragen (Quelle: `ToolProperties.INI`). Je Maschine und Werkzeug-Nummer
(`tool_no`, Abschnittsindex der INI, 0..128) wird genau eine Zeile gehalten – jeder
Upload aktualisiert sie per **UPSERT**. Alle Zeiten werden in **Sekunden** gespeichert;
die Anzeige formatiert sie wieder nach `HH:MM:SS`. Die Umrechnung der INI-Werte
(`HH:MM:SS` → Sekunden) übernimmt der Client.

```
POST {base_url}/api/v1/tool-runtimes
Header:  X-Upload-Token: <UPLOAD_TOKEN>         (gleiches Token wie der Report-Upload)
Body:    application/json
```

Body-JSON:

| Feld | Typ | Beschreibung |
|---|---|---|
| `machine_id` | string (Pflicht) | Maschinen-ID (wie beim Report-Upload). |
| `company` | string | Firma/Kunde (wird an der Maschine gespeichert). |
| `teamviewer_id` | string (optional) | TeamViewer-ID der Maschine. Wird nur gesetzt, wenn mitgeliefert – überschreibt eine vorhandene ID nie mit leer. |
| `tools` | object[] (Pflicht) | Liste der Werkzeuge (siehe unten). |

Je Eintrag in `tools`:

| Feld | Typ | Beschreibung |
|---|---|---|
| `tool_no` | int (Pflicht) | Werkzeug-Nummer (INI-Abschnittsindex). |
| `type` | int | Werkzeugtyp (INI-Feld `Type`). |
| `act_runtime_s` | int | Ist-Laufzeit in Sekunden. |
| `max_runtime_s` | int | Zulässige Max-Laufzeit in Sekunden (`0`/fehlt = kein Limit). |
| `avg_time_per_unit_s` | int | Ø-Zeit pro Einheit in Sekunden. |
| `diameter` | float | Durchmesser. |

Fehlende optionale Felder sind unkritisch.

**Antwort:** `201 Created`, `{"status":"ok","stored":<int>,"overruns":[<tool_no>,…]}`.
`overruns` listet die Werkzeug-Nummern, deren Ist-Laufzeit die Max-Laufzeit
überschreitet (nur bei gesetztem Limit).

**Fehler:** `401` (Token fehlt/falsch), `400` (ungültiges JSON, fehlende
`machine_id`, `tools` keine Liste).

**Anzeige:** Auf der Maschinen-Detailseite (`/machines/{id}`) zeigt der Abschnitt
**„Werkzeug-Laufzeiten"** eine nach Werkzeug-Nr. sortierte Tabelle mit Typ, Laufzeit,
Max-Laufzeit (je `HH:MM:SS`), Auslastung in % und einer ⚠️-Markierung samt
Hervorhebung überschrittener Zeilen, dazu den Zeitpunkt der letzten Aktualisierung.
Ohne Daten erscheint „Noch keine Laufzeitdaten übertragen.".

**Optionale E-Mail-Benachrichtigung:** Pro Maschine lässt sich auf der Detailseite
(nur Admin) der Schalter **„E-Mail-Benachrichtigung bei Laufzeitüberschreitung
senden"** aktivieren (`notify_tool_runtime`, Standard **aus** – „kann, nicht muss").
Ist er aktiv, SMTP konfiguriert und die Maschine einem Kunden zugeordnet, geht bei
einem Upload mit Überschreitung **eine** Sammel-Mail (alle betroffenen Werkzeuge) an
die E-Mail-Adresse des Kunden. Der Versand ist „best effort" und bricht den Upload
nie ab.

## Spindel-Laufzeiten (CNC)

Analog zu den Werkzeug-Laufzeiten kann der Client die **Spindel-Laufzeiten** einer
Maschine übertragen (Quelle: `Spindle.LOG`). Je Maschine und Spindel-Nummer
(`spindle_no`) wird genau eine Zeile gehalten – jeder Upload aktualisiert sie per
**UPSERT**. Zusätzlich wird je Spindel die Aufschlüsselung nach **Drehzahl**
(`speed_label`, z. B. `6000` min⁻¹ oder `Unknown`) geführt; diese Zeilen werden bei
jedem Upload vollständig ersetzt (voller Datei-Upload je Mal). Alle Zeiten werden in
**Sekunden** gespeichert; die Anzeige formatiert sie wieder nach `HH:MM:SS`. Die
Umrechnung der LOG-Werte (`HH:MM:SS` → Sekunden) übernimmt der Client.

```
POST {base_url}/api/v1/spindle-runtimes
Header:  X-Upload-Token: <UPLOAD_TOKEN>         (gleiches Token wie der Report-Upload)
Body:    application/json
```

Body-JSON:

| Feld | Typ | Beschreibung |
|---|---|---|
| `machine_id` | string (Pflicht) | Maschinen-ID (wie beim Report-Upload). |
| `company` | string | Firma/Kunde (wird an der Maschine gespeichert). |
| `teamviewer_id` | string (optional) | TeamViewer-ID der Maschine. Wird nur gesetzt, wenn mitgeliefert – überschreibt eine vorhandene ID nie mit leer. |
| `spindles` | object[] (Pflicht) | Liste der Spindeln (siehe unten). |

Je Eintrag in `spindles`:

| Feld | Typ | Beschreibung |
|---|---|---|
| `spindle_no` | int (Pflicht) | Spindel-Nummer (LOG-Abschnitt `WorkTime_Spindle_N`). |
| `total_runtime_s` | int | Gesamtlaufzeit der Spindel in Sekunden. |
| `speeds` | object[] | Drehzahl-Aufschlüsselung (siehe unten). |

Je Eintrag in `speeds`:

| Feld | Typ | Beschreibung |
|---|---|---|
| `label` | string (Pflicht) | Drehzahl-Bezeichnung (`6000` → `6000 min⁻¹`, `Unknown` → `Unbekannt`). |
| `runtime_s` | int | Laufzeit bei dieser Drehzahl in Sekunden. |

**Antwort:** `201 Created`,
`{"status":"ok","spindles_stored":<int>,"speeds_stored":<int>}`.

**Fehler:** `401` (Token fehlt/falsch), `400` (ungültiges JSON, fehlende
`machine_id`, `spindles` keine Liste).

Es gibt **keine Überschreitungslogik, kein Limit und keine E-Mail-Benachrichtigung** –
eine Spindel hat kein Laufzeit-Maximum.

**Anzeige:** Auf der Maschinen-Detailseite (`/machines/{id}`) zeigt der Abschnitt
**„Spindel-Laufzeiten"** je Spindel die Gesamtlaufzeit (`HH:MM:SS`) und den Zeitpunkt
der letzten Aktualisierung, darunter eine nach Laufzeit absteigend sortierte Tabelle
der Drehzahl-Aufschlüsselung mit Drehzahl, Laufzeit (`HH:MM:SS`) und Anteil in %.
Ohne Daten erscheint „Noch keine Spindel-Laufzeiten empfangen.".

## Hinweis Kopier-Erkennung

Eine Warnung ist ein **Hinweis**, kein Beweis: legitime Hardware-Wechsel (neue
Platte, Mainboard-Tausch) erzeugen ebenfalls eine neue Hardware-ID. Die Warnung
zeigt alle beteiligten Hardware-IDs samt Zeitpunkten, damit ein Mensch den Fall
bewerten kann.

## Datenschutz / DSGVO

Datenschutz-Dokumentation (deutsch) liegt im Ordner [`dsgvo/`](dsgvo/) – siehe
die [Übersicht dort](dsgvo/README.md). Enthalten sind u. a. Datenarten-Inventar,
Datenschutzerklärung, Verzeichnis von Verarbeitungstätigkeiten (Art. 30),
anbieterneutrale Auftragsverarbeitung (Art. 28), technische/organisatorische
Maßnahmen (Art. 32), Lösch­konzept und der Prozess für Betroffenenrechte.

> ⚠️ Es handelt sich um **Vorlagen/Arbeitshilfen, keine Rechtsberatung** –
> vor dem Produktiveinsatz fachkundig prüfen lassen.

## Projektpflege

- **Versionen/Änderungen:** siehe [`CHANGELOG.md`](CHANGELOG.md) (Semantische Versionierung).
- **Offene Aufgaben/Ideen:** siehe [`TODO.md`](TODO.md).
- **Datenschutz/DSGVO:** siehe [`dsgvo/`](dsgvo/).

Konvention: Bei jeder Änderung werden `CHANGELOG.md`, `TODO.md` und diese
`README.md` mitgepflegt.

### CI & automatisierte Pflege (GitHub Actions)

- **Tests (`.github/workflows/tests.yml`):** laufen bei jedem Push/PR
  (SQLite-isoliert, kein PostgreSQL nötig).
- **Doku-Check (`.github/workflows/docs-check.yml`):** schlägt fehl, wenn Code
  geändert wurde, ohne den `CHANGELOG.md` zu pflegen.
- **Dependabot (`.github/dependabot.yml`):** prüft wöchentlich die
  Python-Pakete und die GitHub-Actions und schlägt Aktualisierungen als
  **gesammelte Pull-Requests** vor. Es wird nichts automatisch zusammengeführt
  – jeder Update-PR wird von dir geprüft und bestätigt. Bekannte
  Sicherheitslücken werden zusätzlich automatisch als PR gemeldet.
- **Sicherheits-Audit (`.github/workflows/security-audit.yml`):** prüft die
  Abhängigkeiten bei jedem Push/PR und wöchentlich mit `pip-audit`.
- **Release:** `python scripts/release.py X.Y.Z --push` überführt den Block
  „Unveröffentlicht" des CHANGELOG in einen Versionsabschnitt, setzt `VERSION`
  und (mit `--push`) Commit und Tag `vX.Y.Z`.
- **Tipp – Tests als Pflicht-Merge-Bedingung:** einmalig in GitHub unter
  *Settings → Branches → Protection rule* für `main` „Require status checks to
  pass" aktivieren und `Tests`, `Security-Audit` und `Doku-Check` auswählen.
