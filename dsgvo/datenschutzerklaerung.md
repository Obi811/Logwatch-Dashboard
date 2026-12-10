# Datenschutzerklärung – LogWatch Dashboard (Vorlage)

> ⚠️ **Vorlage, keine Rechtsberatung.** Vor Veröffentlichung durch eine
> fachkundige Person prüfen lassen und alle `[… ]`-Platzhalter ausfüllen.
> Diese Erklärung sollte unter `logwatch.obitron.de` öffentlich erreichbar sein
> (zusammen mit einem Impressum).

## 1. Verantwortlicher

Verantwortlich für die Datenverarbeitung auf dieser Anwendung ist:

```
[Firmenname / Name]
[Straße, Hausnummer]
[PLZ, Ort]
[Land]

E-Mail: [kontakt@…]
Telefon: […]
```

[Falls bestellt:] **Datenschutzbeauftragte:r:** `[Name, Kontakt]`

## 2. Überblick der Verarbeitung

Das LogWatch-Dashboard ist eine **zugangsgeschützte Anwendung** (kein
öffentliches Angebot). Es verarbeitet Daten zur Überwachung und Auswertung von
Maschinen-Logdateien sowie zur Verwaltung der zugehörigen Nutzer- und
Kundenkonten.

## 3. Kategorien verarbeiteter Daten

- **Zugangsdaten:** Benutzername, Passwort (nur als bcrypt-Hash), Rolle.
- **Kundendaten:** Firmenname, E-Mail-Adresse, Ansprechpartner, Notizen,
  Benachrichtigungseinstellungen.
- **Maschinen-/Gerätedaten:** Maschinen-ID, Hardware-ID, TeamViewer-ID,
  Hostname, Zeitstempel.
- **Fehler-/Logdaten:** Fehlerberichte, Fehlerzeilen, Logdateien, Dateipfade,
  Zeitstempel.
- **Kommunikationsdaten:** Kommentare/Notizen zu Meldungen.
- **Server-Protokolldaten:** technisch notwendige Zugriffsdaten (siehe Punkt 6).

## 4. Zwecke und Rechtsgrundlagen

| Zweck | Rechtsgrundlage (Vorschlag, zu prüfen) |
|---|---|
| Bereitstellung/Betrieb des Dashboards, Authentifizierung | Art. 6 Abs. 1 lit. b bzw. f DSGVO |
| Maschinenüberwachung, Fehlerauswertung, Benachrichtigung | Art. 6 Abs. 1 lit. b bzw. f DSGVO |
| IT-Sicherheit, Missbrauchs-/Fehlerabwehr | Art. 6 Abs. 1 lit. f DSGVO |
| Verarbeitung im Kundenauftrag | ggf. Art. 28 DSGVO (Auftragsverarbeitung) |

> Die konkrete Rechtsgrundlage hängt vom Einsatzszenario ab und ist rechtlich
> zu bewerten.

## 5. Empfänger / Auftragsverarbeitung

Zur Bereitstellung der Anwendung werden Dienstleister eingesetzt (z. B. Hosting
und E-Mail-Versand). Mit diesen bestehen, soweit erforderlich, Verträge zur
Auftragsverarbeitung nach Art. 28 DSGVO. Einzelheiten und die Liste der
Unterauftragnehmer: siehe [`auftragsverarbeitung.md`](auftragsverarbeitung.md).

## 6. Server-Protokolldaten

Beim Zugriff auf die Anwendung können durch die eingesetzte Server-/
Proxy-Infrastruktur technisch notwendige Protokolldaten verarbeitet werden
(z. B. IP-Adresse, Zeitpunkt, aufgerufene Ressource, Browserkennung). Diese
dienen dem sicheren und stabilen Betrieb. `[Speicherdauer/Details beim
Hosting-Anbieter prüfen und hier eintragen.]`

## 7. Cookies / Sitzung

Die Anwendung verwendet ein **technisch notwendiges Sitzungs-Cookie** zur
Anmeldung (Session, Standard-Laufzeit 12 Stunden; `Secure` hinter HTTPS). Es
dient ausschließlich der Authentifizierung und erfordert keine Einwilligung.
Es werden **keine** Tracking-/Analyse-Cookies Dritter eingesetzt.

## 8. Speicherdauer

Siehe das Aufbewahrungs- und Löschkonzept in [`loeschkonzept.md`](loeschkonzept.md).
Daten werden gelöscht, sobald der Zweck entfällt bzw. gesetzliche
Aufbewahrungsfristen ablaufen.

## 9. Rechte der betroffenen Personen

Betroffene haben das Recht auf Auskunft (Art. 15), Berichtigung (Art. 16),
Löschung (Art. 17), Einschränkung (Art. 18), Datenübertragbarkeit (Art. 20) und
Widerspruch (Art. 21) sowie ein Beschwerderecht bei einer Aufsichtsbehörde
(Art. 77). Der Ablauf ist in [`betroffenenrechte.md`](betroffenenrechte.md)
beschrieben. Kontakt: `[kontakt@…]`.

## 10. Änderungen

Diese Datenschutzerklärung wird bei Änderungen der Verarbeitung angepasst.
Stand: `[Datum]`.
