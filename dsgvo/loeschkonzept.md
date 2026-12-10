# Aufbewahrungs- und Löschkonzept – Art. 5, 17 DSGVO

> ⚠️ Vorlage/Arbeitshilfe, **keine Rechtsberatung** (siehe [`README.md`](README.md)).
> Fristen `[… ]` sind Vorschläge und müssen fachlich/rechtlich festgelegt werden.

Grundsatz: Personenbezogene Daten werden nur so lange gespeichert, wie sie für
den jeweiligen Zweck erforderlich sind bzw. gesetzliche Aufbewahrungspflichten
bestehen. Danach sind sie zu löschen oder zu anonymisieren.

## 1. Ist-Zustand (wichtig)

- **Fehlerberichte und Logdateien werden aktuell unbegrenzt** gespeichert – es
  gibt **keine automatische Löschung**.
- Beim **Löschen eines Kunden** bleiben zugeordnete Maschinen/Berichte als
  „verwaiste“ Datensätze erhalten (`machines.customer_id` wird auf `NULL`
  gesetzt, `ondelete=SET NULL`).

→ Beides sollte technisch nachgezogen werden (siehe Abschnitt 3).

## 2. Vorgeschlagene Aufbewahrungsfristen

| Datenart | Vorschlag Frist | Auslöser |
|---|---|---|
| Fehlerberichte (`error_reports`) | `[z. B. 12–24 Monate]` | nach Erstellung |
| Logdateien (`data/uploads/`) | `[z. B. 6–12 Monate]` | nach Upload |
| Hardware-Fingerprints | `[solange Maschine aktiv]` + `[…]` | nach letzter Aktivität |
| Inaktive Nutzerkonten | `[z. B. nach X Monaten Inaktivität]` | nach Deaktivierung |
| Kundendaten | bis Vertragsende + `[gesetzl. Fristen]` | nach Vertragsende |
| Kommentare | mit zugehörigem Bericht | bei Löschung des Berichts |

> Hinweis: Handels-/steuerrechtliche Aufbewahrungspflichten (z. B. für
> Rechnungsdaten) sind separat zu betrachten – betrifft das Dashboard i. d. R.
> nicht direkt, aber ggf. angrenzende Systeme.

## 3. Umzusetzende technische Maßnahmen (offen)

- [ ] **Automatische Löschung** alter Fehlerberichte und Logdateien nach Ablauf
      der Frist (geplanter Lauf, z. B. als Kommando + Cron/Timer analog zum
      Digest-Versand)
- [ ] **Vollständige Kundenlöschung**: optionales „hartes“ Löschen inkl.
      zugehöriger Maschinen, Berichte und Logdateien (statt nur `SET NULL`)
- [ ] **Verwaiste Daten** bereinigen (Maschinen/Berichte ohne Kunde)
- [ ] Löschung **protokollieren** (Nachweisbarkeit)

## 4. Löschung auf Antrag (Art. 17)

Anträge betroffener Personen auf Löschung werden nach dem Prozess in
[`betroffenenrechte.md`](betroffenenrechte.md) bearbeitet – unter Beachtung
etwaiger entgegenstehender Aufbewahrungspflichten.
