# Arbeitsregeln für dieses Repository

Maßgeblich ist [docs/SPECIFICATION.md](docs/SPECIFICATION.md) (Version 1.3).
Festlegungen und Freigaben stehen in [docs/DECISIONS.md](docs/DECISIONS.md).

## Freigaben

Jeder Arbeitsschritt braucht einen ausdrücklichen Auftrag des Projektleiters. Insbesondere
**nicht** ohne gesonderten Auftrag:

- Implementierung oder Codeänderungen
- Python-Umgebung oder Abhängigkeiten anlegen
- REW-API-Abfragen, Messungen oder Änderungen an REW-Einstellungen
- Fixtures anlegen oder Rohdaten hochladen
- Commits, Pushes oder Änderungen an der GitHub-Sichtbarkeit (Repository ist privat)

## REW-API

- Ausschließlich `GET`. Kein `POST`, `PUT`, `DELETE`, keine Subscriptions.
- Identität einer Messung ist nur die `uuid`, nie Index oder Titel.
- Abfragen mit `ppo=3`; andere Werte gelten als ungeprüft.

## Daten und Provenienz

- `raw_sha256` wird über die unverändert empfangenen Antwortbytes gebildet (Spezifikation §3).
- Dateien unter `tests/fixtures/` niemals umformatieren, neu serialisieren oder in der
  Zeilenendung ändern (`.gitattributes` schützt sie als Binärdaten).
- Pfadfelder werden nur für eine Veröffentlichung anonymisiert; das Repository bleibt privat.

## Kennzeichnung

Aussagen immer als BESTÄTIGT, ABGELEITET, OFFEN oder FESTLEGUNG kennzeichnen.
Offene Punkte aus Spezifikation §9 nicht als geklärt darstellen.

## Projektgrenze

Kein gemeinsamer Code, keine gemeinsamen Abhängigkeiten und keine gemeinsame Struktur mit
anderen Projekten (insbesondere Spatial-Analyzer). Dateien außerhalb dieses Repositorys
nicht verändern.
