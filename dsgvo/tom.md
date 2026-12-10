# Technische und organisatorische Maßnahmen (TOM) – Art. 32 DSGVO

> ⚠️ Vorlage/Arbeitshilfe, **keine Rechtsberatung** (siehe [`README.md`](README.md)).
> Der Abschnitt „Umgesetzt“ beschreibt den aktuellen technischen Stand des
> Projekts; „Offen/Empfohlen“ listet sinnvolle Ergänzungen.

## 1. Vertraulichkeit

**Umgesetzt**
- **Zugangskontrolle (Anwendung):** interner Login, Passwörter nur als
  **bcrypt-Hash** gespeichert, Sitzungs-Cookie (Session, Standard 12 h).
- **Rollen-/Berechtigungskonzept:** Rollen `admin` / `user` / `kunde`;
  serverseitiges Scoping aller Lese-Routen für Kunden (404 bei fremden
  Maschinen/Meldungen); Benutzer- und Kundenverwaltung nur für Admins.
- **Verschlüsselung sensibler Konfiguration:** SMTP-Passwort
  **Fernet-verschlüsselt** (`password_enc`), nie im Klartext ausgegeben.
- **Transportverschlüsselung:** HTTPS; `Secure`-Cookie hinter HTTPS
  (`SESSION_COOKIE_SECURE`); Proxy-Header-Auswertung für korrekte
  HTTPS-Erkennung.
- **Host-Schutz:** `TrustedHostMiddleware` über `ALLOWED_HOSTS`; CORS restriktiv
  über `API_CORS_ORIGINS` (keine Credentials per CORS).
- **API-Zugang:** Upload-API token-geschützt.

**Offen / empfohlen**
- [ ] **Brute-Force-/Rate-Limit-Schutz** am Login (aktuell nicht vorhanden)
- [ ] **`SameSite`-Attribut** für das Sitzungs-Cookie setzen (CSRF-Härtung)
- [ ] **Datenminimierung** beim Logimport (Windows-Benutzernamen/Pfade in
      `log_path`/`error_lines` anonymisieren) – siehe [`datenarten.md`](datenarten.md)

## 2. Integrität

**Umgesetzt**
- Rollenbasierte Schreibrechte; Schutz des letzten Admin-Kontos.
- Kommentare: nur Autor oder Admin dürfen löschen; leere Kommentare abgelehnt.
- Automatisierte Tests (CI bei Push/PR) und Abhängigkeits-/Security-Audit
  (`pip-audit`, Dependabot).

**Offen / empfohlen**
- [ ] **Audit-/Änderungsprotokoll** für sicherheitsrelevante Aktionen
      (Logins, Benutzer-/Rollenänderungen, Löschungen)

## 3. Verfügbarkeit und Belastbarkeit

**Umgesetzt**
- Betrieb als Dienst (systemd + nginx auf der VM) mit Healthcheck.
- Datenbank-agnostisch (PostgreSQL/MySQL) – Anbieterwechsel ohne Code-Fork.

**Offen / empfohlen**
- [ ] **Backup-Konzept** für Datenbank **und** `data/uploads/` dokumentieren
      (Intervall, Aufbewahrung, Rücksicherungstest) – beim finalen Hosting-
      Anbieter klären
- [ ] Monitoring/Alarmierung bei Ausfall

## 4. Verfahren zur regelmäßigen Überprüfung

- CI-Checks (Tests, Doku-Check, Security-Audit) bei jedem Push/PR.
- Wiederkehrende Prüfung dieser TOM bei relevanten Änderungen.

## 5. Hinweis Hosting-TOM

Ein Teil der TOM (Rechenzentrumssicherheit, physische Zutrittskontrolle,
redundante Stromversorgung, Backup-Infrastruktur) wird vom **Hosting-Anbieter**
erbracht. Dessen TOM sind beim finalen Anbieter anzufordern und hier bzw. beim
AVV abzulegen (siehe [`auftragsverarbeitung.md`](auftragsverarbeitung.md)).
