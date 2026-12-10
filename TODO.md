# TODO / Aufgabenliste – LogWatch Dashboard

Hier können offene Aufgaben, Ideen und Fehler eingetragen werden.
Zum Abhaken einfach `[ ]` in `[x]` ändern. Neue Punkte unten anhängen.

---

## 🔧 Offen

- [ ] Laufzeiten/Uptime-Auswertung je Maschine (Heartbeat auswerten)
- [ ] Aufbewahrungs-/Löschkonzept für alte Logdateien (Speicherplatz)
- [ ] Self-Update/Deploy-Knopf (nur sinnvoll bei eigenem Server mit SSH/systemd)
- [ ] E-Mail-Versand im Windows-Client entfernen (Zentralisierung im Dashboard), sobald der Dashboard-SMTP-Versand live verifiziert ist
- [ ] Mehrere E-Mail-Empfänger pro Kunde (aktuell genau eine Adresse je Kunde)
- [ ] Client-seitige Fehlererkennung deaktivieren (Client überträgt nur noch ins Dashboard; die Erkennung/Benachrichtigung läuft jetzt zentral über den Fehlercode-Katalog)
- [ ] DSGVO: Datenschutzerklärung + Impressum unter `logwatch.obitron.de` veröffentlichen

## 💡 Ideen / Verbesserungen

- [ ] Push-Benachrichtigungen an die mobile App (z.B. bei neuer Kopier-Warnung/neuem Fehler) – bewusst noch nicht Teil der REST-API
- [ ] App-API: Refresh-Token / Token-Widerruf (aktuell nur fester 30-Tage-Token)
- [ ] Benachrichtigung/Erwähnungen bei neuem Kommentar (bewusst noch nicht umgesetzt)
- [ ] Rollenverwaltung über die REST-API (aktuell nur im Web-UI; API liefert nur die eigene Rolle über `/api/v1/me`)
- [ ] E-Mail-/Push-Benachrichtigung bei neuer Kopier-Warnung
- [ ] Export der Fehler-Historie (CSV/Excel)
- [ ] Mehr Diagramme (Fehler je Maschine/Firma, Trend über Wochen)
- [ ] 
- [ ] 

## 🐞 Fehler / Bugs

- [ ] 
- [ ] 
- [ ] 

---

## ✅ Erledigt

- [x] TeamViewer-ID je Maschine: Feld `teamviewer_id` am Modell `Machine` (additive Mini-Migration), Anzeige in Maschinenliste + Detailseite, admin-pflegbares Formular (`POST /machines/{id}/teamviewer-id`). Upload-API (`/api/v1/reports`, `/api/v1/tool-runtimes`, `/api/v1/spindle-runtimes`) nimmt optionales `teamviewer_id` entgegen und speichert es an der Maschine (nur wenn mitgeliefert, nie mit leer überschreiben). Client-Uploader (`logwatch/uploader.py` + Worker) sendet die ID bei Werkzeug-/Spindel-Upload mit. REST-Schemas `MachineSummary`/`MachineDetail` erweitert.
- [x] Techniker-Funktionen Kunden: Suchfeld auf `/customers` (Query `q`, Name/E-Mail/Ansprechpartner, case-insensitive) + Kunden-Detailseite `GET /customers/{id}` mit allen Maschinen des Kunden und Link zur Maschinen-Detailseite.
- [x] Spindel-Laufzeiten (CNC) je Maschine: Tabellen `spindle_runtimes` (Modell `SpindleRuntime`) und `spindle_speed_runtimes` (Modell `SpindleSpeedRuntime`, Drehzahl-Aufschlüsselung), Upload-Endpunkt `POST /api/v1/spindle-runtimes` (Token, UPSERT je `spindle_no`, Drehzahl-Zeilen je Upload vollständig ersetzt), Anzeige „Spindel-Laufzeiten" auf der Maschinen-Detailseite (Gesamtlaufzeit HH:MM:SS, Drehzahl-Tabelle mit Laufzeit und Anteil %). Kein Limit, keine E-Mail.
- [x] Werkzeug-Laufzeiten (CNC) je Maschine: Tabelle `tool_runtimes` (Modell `ToolRuntime`), Upload-Endpunkt `POST /api/v1/tool-runtimes` (Token, UPSERT je `tool_no`), Anzeige „Werkzeug-Laufzeiten" auf der Maschinen-Detailseite (HH:MM:SS, Auslastung %, ⚠️ bei Überschreitung) sowie optionales Maschinen-Flag `notify_tool_runtime` (Standard aus) für eine E-Mail bei Laufzeitüberschreitung (SMTP, an den zugeordneten Kunden)
  - Folge-Ideen: Werkzeug-Benachrichtigung ggf. entprellen (nur bei NEUER Überschreitung mailen statt bei jedem Upload); Laufzeiten auch in den Kunden-Digest aufnehmen
- [x] Release `v0.3.0` geschnürt (DSGVO-Ausbau) – CHANGELOG in Versionsabschnitte `[0.3.0]`/`[0.2.0]` aufgeteilt, Deploy-Archiv `logwatch-dashboard-0.3.0.tar.gz` (VM + cPanel) über die Action „Release-Archiv"
- [x] DSGVO-Dokumentation als Unterordner `dsgvo/` (deutsch, Vorlagen – keine Rechtsberatung): Datenarten-Inventar, Datenschutzerklärung, VVT (Art. 30), anbieterneutrale Auftragsverarbeitung (Art. 28), TOM (Art. 32), Löschkonzept (Art. 5/17), Betroffenenrechte-Prozess
- [x] cPanel-/Shared-Hosting-Kompatibilität als Hauptversion (Host Europe „WebHosting Deluxe", MariaDB/MySQL, Passenger/WSGI, Cron) für `logwatch.obitron.de` – datenbank-agnostisch (eine Codebasis für PostgreSQL + MySQL), `passenger_wsgi.py`, `deploy/cpanel/` (Anleitung, `.env.example`, Digest-Cron-Wrapper), `ALLOWED_HOSTS`/Secure-Cookie/Proxy-Header per Env, erweiterter Release-Workflow, Dialekt-Tests
- [x] Deploypaket + Install-Guide (`deploy/install.sh`, `deploy/package.sh`, `deploy/.env.example`, `deploy/README.md`) + GitHub-Action `release.yml` (Deploy-Archiv als Release-Asset)
- [x] Interner Login (bcrypt, Session-Cookie)
- [x] Upload-API (Token-geschützt) + Healthcheck
- [x] Maschinenübersicht, Fehler-Historie, Detailansicht, Logdatei-Download
- [x] Abschließen/Wieder öffnen von Fehlerberichten
- [x] Kopier-Erkennung (eine Maschinen-ID, mehrere Hardware-IDs)
- [x] Statistik mit Chart.js
- [x] Deployment (systemd + nginx), DB-Init, live unter logwatch-dash.abacusai.cloud
- [x] CI: Integrationstests + Doku-Check bei Push/PR (GitHub Actions)
- [x] Automatisierte Abhängigkeits-Updates per Dependabot (Python + GitHub-Actions, wöchentliche PRs)
- [x] Automatische Sicherheits-Updates bei bekannten Schwachstellen (Dependabot Security)
- [x] Sicherheits-Audit der Abhängigkeiten per `pip-audit` (CI-Workflow `Security-Audit`)
- [x] Automatisierte Doku-Pflege: Release-Skript `scripts/release.py`
- [x] Benutzerverwaltung im UI (Konten anlegen, Passwort ändern, löschen) unter `/users`
- [x] DSGVO: Login-Härtung – prozessinterner Brute-Force-/Rate-Limit-Schutz (`LOGIN_MAX_ATTEMPTS`/`LOGIN_LOCKOUT_SECONDS`, HTTP 429 + `Retry-After`), `SameSite`-Cookie-Attribut (`SESSION_COOKIE_SAMESITE`) und optionales Login-Audit-Log (`LOGIN_AUDIT_LOG`) in `app/login_guard.py` – siehe `dsgvo/tom.md`
- [x] DSGVO: Log-/Daten-Anonymisierung – Freitext-Bereinigung (Benutzernamen/Pfade, IP, E-Mail) + Pseudonymisierung von Hostnamen, konfigurierbar per `ANONYMIZE_ON_IMPORT` sowie Bulk-Kommando `python -m app.anonymize_reports` (`app/anonymize.py`)
- [x] DSGVO: Datenexport je Kunde/Maschine (Auskunft/Portabilität) als JSON/CSV (`GET /customers/{id}/export(.csv)`, `GET /machines/{id}/export`, `app/export_data.py`) – siehe `dsgvo/betroffenenrechte.md`
- [x] DSGVO: vollständige (harte) Kundenlöschung inkl. Maschinen, Berichte, Kommentare, Fingerprints und Logdateien (`POST /customers/{id}/delete-hard`, `app/deletion.py`, getrennter Button mit Bestätigung) – bisheriges `SET-NULL`-Verhalten bleibt Standard
- [x] DSGVO: automatische Löschung alter Fehlerberichte/Logdateien nach Frist (`ERROR_REPORT_RETENTION_DAYS`, `app/retention.py`, Kommando `python -m app.purge_reports`, systemd-Units `logwatch-retention.service`/`.timer`) – siehe `dsgvo/loeschkonzept.md`
- [x] Versions-/Update-Hinweis (GitHub-Release-Prüfung, Variante 1)
- [x] App-Unterstützung / REST-API (`/api/v1`): token-authentifizierte JSON-API (Login, me, overview, machines, warnings+acknowledge, reports), CORS, Swagger-Doku unter `/docs`
- [x] Kommentarfunktion für Meldungen (Web-UI + REST-API): anlegen/löschen, nur Autor oder Admin darf löschen, leere Kommentare abgelehnt
- [x] Rollensystem (Admin/Benutzer): `role`-Spalte, `require_admin`-Absicherung der Benutzerverwaltung (Web + API), Rollenwahl/-umstellung im UI, Schutz des letzten Admins, `role` in `/api/v1/me`
- [x] Kundenverwaltung (`/customers`, nur Admin): Kunden anlegen/bearbeiten/löschen, Maschinen-Zuordnung, E-Mail-Einstellungen (Intervall, Sofort-Mail), Test-Mail – Tabellen `customers` + `machines.customer_id`
- [x] Rolle `kunde` + Kunden-Login (`users.customer_id`): serverseitiges Scoping aller Lese-Routen, keine Schreibaktionen/Verwaltung, 404 bei fremden Maschinen/Meldungen
- [x] SMTP-Konfiguration im UI (`/settings/smtp`, nur Admin): Passwort Fernet-verschlüsselt (`password_enc`), nie im Klartext ausgegeben, Fallback auf `SMTP_*`-Env, Test-Mail
- [x] E-Mail-Versand (HTML, deutsch): Sofort-Fehler-Mail beim Upload + Sammelbericht (Digest) je Kunde mit Kennzahlen und Aufschlüsselung je Maschine (ohne Kommentare)
- [x] Fehlercode-Katalog (`/error-codes`, nur Admin): Tabelle `error_codes` + idempotenter Seed aus `data/error_codes_seed.json` (2343 Codes), Suche/Filter/Pagination, Anlegen/Bearbeiten/Löschen, Inline-notify-Umschalter; Sofort-Benachrichtigung je Fehlercode über das `notify`-Flag steuerbar (rückwärtskompatibel)
- [x] Automatischer Digest-Versand: Kommando `python -m app.send_digests` (idempotent, `--dry-run`/`--customer-id`) + systemd-Timer/-Service in `deploy/` sowie dokumentierte Cron-Zeile
- [x] Layout der Admin-Seiten (`/customers`, `/users`, `/settings/smtp`): zweispaltiges, responsives CSS-Grid – nutzt die Seitenbreite (schmales Panel links, breite Tabellen/Formulare rechts), stapelt auf dem Smartphone sauber untereinander
- [x] Dashboard-weites Layout aller Seiten: wiederverwendbare Muster `.table-wrap` (breite Tabellen scrollen horizontal statt zu brechen – Übersicht, Maschinen, Fehlerberichte, Warnungen, Statistik) und `.detail-grid` (2-spaltiges Detail-Layout für Maschinen-/Bericht-Detail, stapelt ≤ 880 px) – nutzt die volle Breite auf Desktop, sauber responsiv auf dem Smartphone
- [x] Navigationsleiste (Topbar) für Smartphones responsiv: bricht ab ≤ 820 px um (Marke + Benutzer oben, Navigationslinks mehrzeilig darunter) statt die Links über den Bildschirmrand hinaus abzuschneiden; Desktop bleibt einzeilig
