# Verzeichnis von Verarbeitungstätigkeiten (VVT) – Art. 30 DSGVO

> ⚠️ Vorlage/Arbeitshilfe, **keine Rechtsberatung** (siehe [`README.md`](README.md)).
> Platzhalter `[… ]` ausfüllen und durch eine fachkundige Person prüfen lassen.

Das VVT ist eine interne Dokumentation (nicht zu veröffentlichen), die auf
Verlangen der Aufsichtsbehörde vorzulegen ist. Je nach Einordnung wird es als
**Verantwortlicher** (Art. 30 Abs. 1) und/oder als **Auftragsverarbeiter**
(Art. 30 Abs. 2) geführt.

## A. Stammdaten

```
Verantwortlicher:        [Firmenname / Name, Anschrift, Kontakt]
[ggf.] Datenschutzbeauftragte:r: [Name, Kontakt]
Stand/Version:           [Datum]
```

## B. Verarbeitungstätigkeit 1 – Betrieb des LogWatch-Dashboards (als Verantwortlicher)

| Feld | Inhalt |
|---|---|
| Bezeichnung | Betrieb des LogWatch-Dashboards (Nutzer-/Kundenverwaltung, Maschinenüberwachung) |
| Zwecke | Authentifizierung, Maschinenüberwachung, Fehlerauswertung, Benachrichtigung |
| Betroffene | Interne Nutzer:innen, Ansprechpartner:innen der Kunden |
| Datenkategorien | Zugangsdaten, Kundenstamm, Maschinen-/Gerätedaten, Fehler-/Logdaten, Kommentare (Details: [`datenarten.md`](datenarten.md)) |
| Empfänger | Hosting-Anbieter, E-Mail-/SMTP-Anbieter (Auftragsverarbeitung) |
| Drittlandtransfer | `[Ja/Nein – vom final gewählten Anbieter abhängig; falls ja: Garantien nach Art. 44 ff.]` |
| Löschfristen | siehe [`loeschkonzept.md`](loeschkonzept.md) |
| TOM | siehe [`tom.md`](tom.md) |
| Rechtsgrundlage | `[Art. 6 Abs. 1 lit. b/f – zu prüfen]` |

## C. Verarbeitungstätigkeit 2 – Verarbeitung im Kundenauftrag (als Auftragsverarbeiter)

> Nur relevant, falls die Daten eines Kunden in seinem Auftrag verarbeitet
> werden. Dann ist der Kunde Verantwortlicher.

| Feld | Inhalt |
|---|---|
| Bezeichnung | Verarbeitung von Maschinen-/Fehlerdaten im Auftrag des Kunden `[Name]` |
| Auftraggeber (Verantwortlicher) | `[Kunde: Name, Anschrift, Kontakt]` |
| Kategorien der Verarbeitung | Erfassung, Speicherung, Auswertung, Benachrichtigung |
| Datenkategorien | Maschinen-/Gerätedaten, Fehler-/Logdaten, Kontaktdaten |
| Unterauftragnehmer | Hosting, E-Mail (siehe [`auftragsverarbeitung.md`](auftragsverarbeitung.md)) |
| Drittlandtransfer | `[Ja/Nein]` |
| TOM | siehe [`tom.md`](tom.md) |
| Grundlage | Auftragsverarbeitungsvertrag (AVV) nach Art. 28 DSGVO |

## D. Pflege

Das VVT ist bei jeder Änderung der Verarbeitung (neue Datenarten, neue
Dienstleister, neue Zwecke) zu aktualisieren.
