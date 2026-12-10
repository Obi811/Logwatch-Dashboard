# DSGVO-Dokumentation – LogWatch Dashboard

Dieser Ordner bündelt die Datenschutz-Dokumentation für das LogWatch-Dashboard
(geplante Produktiv-Adresse: `logwatch.obitron.de`). Ziel ist, die
Anforderungen der DSGVO (Datenschutz-Grundverordnung) für den Betrieb des
Dashboards nachvollziehbar und pflegbar an einem Ort zu halten.

> ⚠️ **Wichtiger Hinweis – keine Rechtsberatung.**
> Alle Dokumente in diesem Ordner sind **Vorlagen und Arbeitshilfen**, die aus
> dem technischen Stand des Projekts abgeleitet wurden. Sie ersetzen **keine**
> rechtliche Prüfung. Vor dem produktiven Einsatz sollten die Inhalte von einer
> fachkundigen Person (Datenschutzbeauftragte:r, Fachanwält:in für IT-/
> Datenschutzrecht) geprüft und auf die tatsächlichen Verhältnisse angepasst
> werden. Alle mit `[… ]` markierten Platzhalter sind vor Verwendung
> auszufüllen.

## Inhalt

| Datei | Inhalt |
|---|---|
| [`datenarten.md`](datenarten.md) | Inventar der verarbeiteten personenbezogenen Daten (was wird wo gespeichert) |
| [`datenschutzerklaerung.md`](datenschutzerklaerung.md) | Vorlage für die Datenschutzerklärung des Dashboards |
| [`verzeichnis-verarbeitungstaetigkeiten.md`](verzeichnis-verarbeitungstaetigkeiten.md) | Verzeichnis von Verarbeitungstätigkeiten (VVT, Art. 30 DSGVO) |
| [`auftragsverarbeitung.md`](auftragsverarbeitung.md) | Auftragsverarbeitung (Art. 28 DSGVO), anbieterneutral – Hosting, E-Mail, Unterauftragnehmer |
| [`tom.md`](tom.md) | Technische und organisatorische Maßnahmen (TOM, Art. 32 DSGVO) |
| [`loeschkonzept.md`](loeschkonzept.md) | Aufbewahrungs- und Löschkonzept (Art. 5, 17 DSGVO) |
| [`betroffenenrechte.md`](betroffenenrechte.md) | Prozess für Betroffenenrechte (Auskunft, Löschung, Export …) |

## Rollen im Datenschutz (Kurzüberblick)

Je nach Einsatzszenario können zwei Konstellationen auftreten – beide sind in
den Dokumenten berücksichtigt:

1. **Du als Verantwortlicher** für die Daten deiner eigenen Nutzer:innen und
   deines Betriebs (interne Accounts, eigene Maschinen).
2. **Du als Auftragsverarbeiter** für deine Kunden, wenn deren Maschinen-,
   Fehler- und Kontaktdaten im Dashboard verarbeitet werden. In diesem Fall ist
   der jeweilige Kunde Verantwortlicher und benötigt ggf. einen
   Auftragsverarbeitungsvertrag (AVV) mit dir (siehe
   [`auftragsverarbeitung.md`](auftragsverarbeitung.md)).

Welche Konstellation konkret gilt, ist eine rechtliche Einordnung und sollte
geprüft werden.

## Offene Punkte / To-dos (Technik)

Diese Punkte sind aus der Analyse abgeleitet und werden als **separate
Code-Änderungen** umgesetzt (nicht Teil dieses reinen Dokumentations-Standes):

- [ ] Aufbewahrungs-/Löschfristen technisch durchsetzen (automatische Löschung
      alter Fehlerberichte und Logdateien) → siehe [`loeschkonzept.md`](loeschkonzept.md)
- [ ] Vollständige Löschung eines Kunden inkl. zugehöriger Maschinen, Berichte
      und Logdateien (aktuell bleiben Maschinen/Berichte verwaist)
- [ ] Datenexport je Betroffenem/Kunde (Auskunft/Portabilität) → siehe
      [`betroffenenrechte.md`](betroffenenrechte.md)
- [ ] Datenminimierung bei Logimport: Windows-Benutzernamen/Pfade in
      `log_path`/`error_lines` anonymisieren → siehe [`datenarten.md`](datenarten.md)
- [ ] Login-Härtung: Brute-Force-/Rate-Limit-Schutz, `SameSite`-Cookie-Attribut,
      optionales Audit-Log → siehe [`tom.md`](tom.md)
- [ ] Datenschutzerklärung + Impressum unter `logwatch.obitron.de` verlinken
