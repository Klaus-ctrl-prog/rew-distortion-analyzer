# Arbeitsregeln für dieses Repository

Maßgeblich ist [docs/SPECIFICATION.md](docs/SPECIFICATION.md) (Version 1.4).
Festlegungen und Freigaben stehen in [docs/DECISIONS.md](docs/DECISIONS.md).

## Freigaben

Jeder Arbeitsschritt braucht einen ausdrücklichen Auftrag des Projektleiters. Insbesondere
**nicht** ohne gesonderten Auftrag:

- Implementierung oder Codeänderungen
- Python-Umgebung oder Abhängigkeiten anlegen
- REW-API-Abfragen, Messungen oder Änderungen an REW-Einstellungen
- Fixtures anlegen oder Rohdaten hochladen
- Commits, Pushes oder Änderungen an der GitHub-Sichtbarkeit (Repository ist seit 04.12.2026 **öffentlich**, MIT)

## REW-API

- Ausschließlich `GET`. Kein `POST`, `PUT`, `DELETE`, keine Subscriptions.
- **REW-UUIDs sind ausschließlich sitzungsgebundene Zugriffsschlüssel** (FESTLEGUNG Projektleiter, 13.12.2026). Innerhalb einer Abrufsitzung adressiert nur die `uuid` eine Messung, nie Index oder Titel. Dauerhafte Identität: `identity.durable_identity`, also Daten-SHA-256 der Distortion-Rohantworten plus Merkmale. Jede neue Sitzung erfordert eine erneute Prüfung gegen diese, nicht gegen eine notierte UUID. Hintergrund: REW vergibt beim Laden einer `.mdat` ohne gespeicherte UUID (REW 5.20) jedes Mal eine neue, und kopierte Dateien tragen gleiche UUIDs.
- Abfragen mit `ppo=3`; andere Werte gelten als ungeprüft.

## Daten und Provenienz

- `raw_sha256` wird über die unverändert empfangenen Antwortbytes gebildet (Spezifikation §3).
- Dateien unter `tests/fixtures/` niemals umformatieren, neu serialisieren oder in der
  Zeilenendung ändern (`.gitattributes` schützt sie als Binärdaten).
- Das Repository ist öffentlich: keine Pfade, Gerätenamen, Seriennummern oder persönlichen Angaben in Fixtures, Tests, Doku oder Commits. Pfadfelder vor dem Einchecken anonymisieren.

## Datengrundlage (FESTLEGUNG Projektleiter, 13.12.2026)

Entscheidend ist, welche Daten REW bei der jeweiligen Auswertung tatsächlich verwendet hat. Das gilt ebenso für jede Software, bestehende und neue, und jede REW-Version: vor dem ersten Einsatz (bestehende Software vor der nächsten davon abhängigen Prüfung) Version festhalten und die Grundlage wie unten belegen. Vor jeder Prüfung und jedem Vergleich REW gegen eigene Rechnung:

- **Werkzeugstand:** REW-Version, API-Version und SHA-256 von `GET /doc.json` festhalten und gegen den Stand der Festlegung vergleichen. Updates können still umstellen. Bei Abweichung gelten Ergebnisse nur für den alten Stand, bis ein Rückvergleich vorliegt.
- **Datengrundlage belegt**, je Abfrage aus der echten Antwort:
  - Endpunkt und alle Parameter (`unit`, `ppo`);
  - die Verarbeitungsschritte von REW, getrennt und in Reihenfolge;
  - Erzeugungsversion (`rew_version` der Messung) und Abrufversion;
  - **Zustand in REW**, der die Antwort ändert, z. B. Auswahlzustand (dBFS-THD, 04.12.2026) oder Anzeigeeinstellungen.
- **Auch jede GUI-Nutzung** (REW-GUI, andere Oberflächen): Version, Einstellungen und Verarbeitungsschritte per Screenshot oder Export belegen, verborgenen Zustand (Auswahl, Anzeigeeinstellung) erfassen. Nicht Belegtes ist **OFFEN**.
- **Pegelbezug** belegen: Bezugsgröße und Herkunft (z. B. dBFS, dBr, Full Scale, Grundton), Umrechnung, Zeitpunkt in der Kette, Ergebnis mit und ohne Bezugsumrechnung.
- **Abrufparameter sind Verarbeitungsschritte** (Lehre Z7, 13.12.2026): `ppo` und `unit` gehören zur Kette und werden je Abruf protokolliert. Ein REW-Abruf mit `ppo=96` glättet nachweislich erneut. Was `ppo=3` bei der Distortion-Antwort intern bewirkt (Bandmittel oder Stützstellen), ist unbelegt und wird vor jeder neuen Auswertung, die davon abhängt, geprüft.
- **Metadaten belegen den Inhalt nicht.** Felder wie `smoothing` oder `unit` werden durch eine Identitätskontrolle am Inhalt bestätigt.
- Ein Beleg für einen anderen Abrufweg oder Zustand zählt nicht. Ein unbelegter Punkt bedeutet: kein Vergleich wird gewertet (**OFFEN**).
- Vor jedem Vergleich: zweimal abfragen (Rauschniveau), unabhängig berechnete Wahrheit und den alten Befund reproduzieren, bevor seine Ursache gesucht wird.

## Kennzeichnung

Aussagen immer als BESTÄTIGT, ABGELEITET, OFFEN oder FESTLEGUNG kennzeichnen.
Offene Punkte aus Spezifikation §9 nicht als geklärt darstellen.

## Projektgrenze

Kein gemeinsamer Code, keine gemeinsamen Abhängigkeiten und keine gemeinsame Struktur mit
anderen Projekten (insbesondere Spatial-Analyzer). Dateien außerhalb dieses Repositorys
nicht verändern.
