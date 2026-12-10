# Verarbeitete personenbezogene Daten – Inventar

> ⚠️ Vorlage/Arbeitshilfe, **keine Rechtsberatung** (siehe [`README.md`](README.md)).

Dieses Inventar listet auf, welche personenbezogenen bzw. potenziell
personenbeziehbaren Daten das Dashboard verarbeitet, wo sie gespeichert werden
und wie lange. Grundlage ist der tatsächliche Datenbankstand des Projekts
(`app/models.py`). Es dient als Basis für Datenschutzerklärung, VVT und
Löschkonzept.

## Übersicht der Datenspeicher (Tabellen)

| Tabelle | Personenbezogene / -beziehbare Felder | Zweck | Kategorie |
|---|---|---|---|
| `users` | `username`, `password_hash` (bcrypt), `role`, `customer_id` | Zugang/Authentifizierung, Rollen | Nutzerkonten |
| `customers` | `name` (Firma), `email`, `contact` (Ansprechpartner), `note` | Kundenstamm, Benachrichtigung | Kundendaten |
| `smtp_settings` | `host`, `port`, `username`, `password_enc` (Fernet-verschlüsselt), `from_email`, `from_name` | E-Mail-Versand | Konfiguration/Zugangsdaten |
| `machines` | `machine_id`, `company`, `notes`, Zeitstempel, `customer_id` | Maschinenverwaltung | Betriebsdaten (ggf. beziehbar) |
| `hardware_fingerprints` | `hardware_id`, `teamviewer_id`, `hostname`, Zeitstempel | Geräteerkennung / Kopier-Hinweis | Technische Kennungen |
| `error_reports` | `machine_id`, `hardware_id`, `teamviewer_id`, `hostname`, `error_lines`, `log_filename`, `log_path`, Zeitstempel | Fehler-Historie | **erhöhtes Risiko** (s. u.) |
| `comments` | `body` (Freitext), `user_id` | Notizen/Kommunikation | Freitext |
| `error_codes` | – (Katalog, kein Personenbezug) | Fehlercode-Katalog | keine |

## Besonders zu beachten

- **`error_reports.log_path` / `error_reports.error_lines`:** Diese Felder
  stammen aus den Logdateien der Windows-Clients. Pfade enthalten häufig den
  **Windows-Benutzernamen** (z. B. `C:\Users\<Name>\...`), und Logzeilen können
  weitere Umgebungsdetails enthalten. Das ist potenziell personenbeziehbar.
  → **Empfehlung (Datenminimierung, Art. 5 DSGVO):** Benutzernamen/Pfade beim
  Import anonymisieren bzw. kürzen. *(Technische Umsetzung offen.)*
- **`hardware_fingerprints.teamviewer_id` / `hostname`:** eindeutige technische
  Kennungen eines Geräts/Arbeitsplatzes – je nach Kontext einer Person
  zuordenbar.
- **`smtp_settings.password_enc`:** SMTP-Passwort, **Fernet-verschlüsselt**
  (Schlüssel aus `SECRET_KEY` abgeleitet, `app/crypto.py`), wird nie im Klartext
  ausgegeben.
- **`users.password_hash`:** Passwörter werden **nur als bcrypt-Hash**
  gespeichert, nie im Klartext.

## Logdateien im Dateisystem

Neben der Datenbank werden hochgeladene Logdateien unter `data/uploads/`
gespeichert (eindeutiger Dateiname). Auch diese zählen zum Datenbestand und
fallen unter das Löschkonzept (siehe [`loeschkonzept.md`](loeschkonzept.md)).

## Herkunft der Daten

- **Direkt eingegeben** (Web-UI): Nutzerkonten, Kundenstamm, SMTP-Einstellungen,
  Kommentare, Notizen.
- **Automatisch übertragen** (Upload-API der Windows-Clients): Maschinen-/
  Hardware-Kennungen, Fehlerberichte, Logdateien.

## Empfänger

- **Hosting-Anbieter** (Server-/Datenbankbetrieb) – Auftragsverarbeitung, siehe
  [`auftragsverarbeitung.md`](auftragsverarbeitung.md).
- **E-Mail-/SMTP-Anbieter** – beim Versand von Fehler- und Sammelmeldungen.
- Intern: Admin-, Benutzer- und Kunden-Rollen gemäß serverseitigem Scoping.
