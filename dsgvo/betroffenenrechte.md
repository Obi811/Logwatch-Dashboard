# Betroffenenrechte – Prozess (Art. 12–22 DSGVO)

> ⚠️ Vorlage/Arbeitshilfe, **keine Rechtsberatung** (siehe [`README.md`](README.md)).

Betroffene Personen können ihre Rechte gegenüber dem Verantwortlichen geltend
machen. Dieses Dokument beschreibt den internen Ablauf zur fristgerechten
Bearbeitung (**grundsätzlich innerhalb eines Monats**, Art. 12 Abs. 3).

## 1. Rechte im Überblick

| Recht | Artikel | Was ist zu tun |
|---|---|---|
| Auskunft | Art. 15 | Zusammenstellung aller gespeicherten Daten der Person |
| Berichtigung | Art. 16 | Falsche Daten korrigieren |
| Löschung („Vergessenwerden“) | Art. 17 | Daten löschen, soweit keine Aufbewahrungspflicht entgegensteht |
| Einschränkung | Art. 18 | Verarbeitung einschränken/sperren |
| Datenübertragbarkeit | Art. 20 | Daten in strukturiertem, gängigem Format bereitstellen |
| Widerspruch | Art. 21 | Verarbeitung auf Grundlage berechtigter Interessen stoppen |
| Beschwerde | Art. 77 | Hinweis auf zuständige Aufsichtsbehörde |

## 2. Ablauf (intern)

1. **Eingang** des Antrags erfassen (Datum, Person, Anliegen) – Kontakt:
   `[kontakt@…]`.
2. **Identität prüfen** (Missbrauch vermeiden; keine überschießende
   Datenabfrage).
3. **Daten zusammenstellen** über alle relevanten Tabellen (siehe
   [`datenarten.md`](datenarten.md)): `users`, `customers`, `machines`,
   `hardware_fingerprints`, `error_reports`, `comments` sowie Logdateien in
   `data/uploads/`.
4. **Maßnahme** durchführen (Auskunft erteilen / berichtigen / löschen /
   einschränken / exportieren).
5. **Antwort** fristgerecht (≤ 1 Monat) und **dokumentieren**.

## 3. Technische Unterstützung (Stand / offen)

**Vorhanden**
- Berichtigung/Löschung einzelner Datensätze über das Web-UI (Benutzer-,
  Kunden-, Kommentarverwaltung).

**Offen / empfohlen**
- [ ] **Datenexport je Person/Kunde** (Auskunft/Portabilität) als strukturierte
      Datei (z. B. JSON/CSV) – bündelt alle zugehörigen Datensätze
- [ ] **Vollständige Löschroutine** je Kunde inkl. Maschinen, Berichte,
      Logdateien (siehe [`loeschkonzept.md`](loeschkonzept.md))
- [ ] Löschung/Export **protokollieren**

## 4. Grenzen

Löschung kann durch gesetzliche Aufbewahrungspflichten oder berechtigte
Interessen (z. B. IT-Sicherheit, Nachweisführung) eingeschränkt sein. Solche
Fälle sind zu begründen und zu dokumentieren.
