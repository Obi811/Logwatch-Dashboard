# Auftragsverarbeitung (Art. 28 DSGVO) – anbieterneutral

> ⚠️ Vorlage/Arbeitshilfe, **keine Rechtsberatung** (siehe [`README.md`](README.md)).

Dieses Dokument ist bewusst **anbieterneutral** gehalten, weil der finale
Hosting-Anbieter noch nicht feststeht. Es beschreibt, **welche Verträge
nötig** sind und **was ein Auftragsverarbeitungsvertrag (AVV) abdecken muss** –
unabhängig davon, für welchen konkreten Anbieter du dich entscheidest.

## 1. Grundprinzip

Immer wenn ein **externer Dienstleister** personenbezogene Daten **in deinem
Auftrag** verarbeitet (er bestimmt nicht selbst über Zweck/Mittel), braucht es
nach **Art. 28 DSGVO einen Auftragsverarbeitungsvertrag (AVV)**. Typische Fälle
beim LogWatch-Dashboard:

| Dienstleister-Typ | Wofür | AVV nötig? |
|---|---|---|
| **Hosting-/Server-Anbieter** | Betrieb von Anwendung + Datenbank, Speicherung der Logdateien | Ja |
| **E-Mail-/SMTP-Anbieter** | Versand von Fehler- und Sammelmeldungen | Ja, sofern personenbezogene Inhalte übermittelt werden |
| **Weitere (Backup, Monitoring, CDN …)** | je nach Einsatz | Ja, falls personenbezogene Daten verarbeitet werden |

## 2. Checkliste: AVV mit dem (finalen) Anbieter

Vor dem Produktivbetrieb mit dem gewählten Anbieter:

- [ ] AVV nach Art. 28 DSGVO abgeschlossen (die meisten seriösen Anbieter
      stellen einen Standard-AVV im Kundenbereich bereit)
- [ ] Liste der **Unterauftragnehmer** des Anbieters geprüft
- [ ] **Serverstandort / Drittlandtransfer** geklärt (EU/EWR bevorzugt; bei
      Drittland: Garantien nach Art. 44 ff., z. B. EU-Standardvertragsklauseln)
- [ ] **TOM** des Anbieters dokumentiert/abgelegt (Rechenzentrum, Zugriffsschutz,
      Verschlüsselung, Backup)
- [ ] Regelungen zu **Löschung/Rückgabe** der Daten nach Vertragsende

## 3. Was ein AVV inhaltlich abdecken muss (Art. 28 Abs. 3)

- Gegenstand, Dauer, Art und Zweck der Verarbeitung
- Art der personenbezogenen Daten und Kategorien Betroffener
- Weisungsgebundenheit (Verarbeitung nur auf dokumentierte Weisung)
- Vertraulichkeitsverpflichtung der eingesetzten Personen
- Technische und organisatorische Maßnahmen (Art. 32)
- Regelungen zu Unterauftragnehmern (Genehmigung, gleichwertige Pflichten)
- Unterstützung bei Betroffenenrechten und Meldepflichten
- Löschung oder Rückgabe nach Auftragsende
- Nachweis-/Kontrollrechte (Audits)

## 4. Liste der Unterauftragnehmer (auszufüllen)

Diese Liste gehört gepflegt und ggf. in der Datenschutzerklärung referenziert.

| Dienstleister | Leistung | Standort / Drittland | AVV vorhanden | Stand |
|---|---|---|---|---|
| `[Hosting-Anbieter – final offen]` | Hosting/Datenbank/Speicher | `[EU/EWR? …]` | `[ ] ja / [ ] nein` | `[Datum]` |
| `[E-Mail-/SMTP-Anbieter]` | E-Mail-Versand | `[…]` | `[ ] ja / [ ] nein` | `[Datum]` |

> **Hinweis zum Hosting:** Als ein möglicher Kandidat wurde Host Europe
> („WebHosting Deluxe“, cPanel/MariaDB) betrachtet; der finale Anbieter kann
> jedoch ein anderer sein. Unabhängig vom Anbieter gilt obige Checkliste –
> trage den **tatsächlich gewählten** Anbieter samt AVV, Standort und
> Unterauftragnehmern in die Tabelle ein.

## 5. Wenn du selbst Auftragsverarbeiter deiner Kunden bist

Verarbeitest du Maschinen-/Fehlerdaten **im Auftrag eines Kunden**, ist der
Kunde Verantwortlicher und du sein Auftragsverarbeiter. Dann benötigst du einen
**AVV mit dem Kunden** und listest deine Hosting-/E-Mail-Anbieter dort als
Unterauftragnehmer. Eine AVV-Vorlage für diesen Fall sollte ebenfalls
bereitgehalten werden. *(Rechtlich prüfen lassen.)*
