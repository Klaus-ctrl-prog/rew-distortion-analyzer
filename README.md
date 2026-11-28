# REW-Verzerrungsanalysator

Eigenständiges Werkzeug zur Auswertung von Verzerrungsdaten (THD, Harmonische H2–H9,
Noise, Harmonischenprofil) aus der REST-API von Room EQ Wizard (REW).

> **Status:** Stufe 1 (Analyse), Stufe 2a (lokaler Datei-Loader), Stufe 2b (Live-GET-Adapter),
> Stufe 3a (Mehrmessungs-Vergleich), Stufe 3b (UUID-Modus über die lokale REW-API) und Stufe 3c
> (Frequenzen mit `PROFILE_INCOMPLETE`) sind umgesetzt. Grundlage ist die
> [Spezifikation 1.4](docs/SPECIFICATION.md), freigegeben am 28.11.2026. Die Stufen 3a bis 3c stehen
> in §12 bis §12.2 und sind in Version 1.5 noch nicht freigegeben. Weitere Teile von Stufe 3 sind nicht spezifiziert.

## Umfang (Stufe 1)

- THD, Harmonische H2–H9, Harmonischenprofil, Noise und Fundamentalpegel über der Frequenz
- nur REW-Messungen vom Typ `THD vs frequency with stimulus sine sweep`
- nur lesender Zugriff auf die REW-API (`GET`)
- Qualitätsbewertung und Vergleich zwischen Messungen

Nicht enthalten: Kompression, IMD, Stepped- und RTA-Daten, Spannungs-/Leistungsangaben,
schreibende API-Aufrufe und Subscriptions. Details: [Spezifikation §1](docs/SPECIFICATION.md#1-umfang-und-aussagegrenze).

**Aussagegrenze:** Die Tests belegen die korrekte Interpretation und Reproduktion der
REW-Daten, nicht die absolute physikalische Messgenauigkeit.

## Projektgrenze

Vollständig eigenständig. Keine gemeinsame Architektur, kein gemeinsamer Code, keine
gemeinsamen Abhängigkeiten und keine gemeinsame Projektstruktur mit anderen Projekten
(insbesondere Spatial-Analyzer).

## Struktur

```
docs/
  SPECIFICATION.md   Spezifikation 1.4 (maßgeblich)
  DECISIONS.md       Festlegungen und Freigaben
src/rew_distortion/  Paket (Stufen 1, 2a, 2b, 3a)
tests/fixtures/      REW-Rohantworten des Erfassungslaufs (siehe README dort)
```

Geplante Module laut Spezifikation §7: `api_adapter` → `parser` → `model` → `quality`
→ `analysis` → `report`.

## Arbeitsregeln

Siehe [CLAUDE.md](CLAUDE.md). Kurz: keine REW-Abfragen, Messungen, Fixtures oder
Implementierung ohne ausdrücklichen Auftrag; offene Punkte (Spezifikation §9) bleiben OFFEN.
