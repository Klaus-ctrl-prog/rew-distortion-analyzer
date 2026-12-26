# REW-Verzerrungsanalysator

Eigenständiges Werkzeug zur Auswertung von Verzerrungsdaten (THD, Harmonische H2–H9,
Noise, Harmonischenprofil) aus der REST-API von Room EQ Wizard (REW).

> **Status (04.12.2026):** Umgesetzt sind Stufe 1 (Analyse), Stufe 2a (lokaler Datei-Loader),
> Stufe 2b (Live-GET-Adapter), Stufe 3a (Mehrmessungs-Vergleich), Stufe 3b (UUID-Modus über die
> lokale REW-API), Stufe 3c (Frequenzen mit `PROFILE_INCOMPLETE`) und Stufe 4 (Messketten-Prüfung:
> Abstandstest nah/fern und `FUNDAMENTAL_DIP_ARTIFACT`) sowie Stufe 3d (Live-Zusatzprüfung: dBr-Gegenprobe,
> Messketten-Momentaufnahme). Freigegeben ist die
> [Spezifikation 1.4](docs/SPECIFICATION.md) (28.11.2026). Die Stufen 3a bis 4 und 3d stehen in §12 bis §14
> und gehören zur noch nicht freigegebenen Version 1.5. Der UUID-Modus von Stufe 3b und 4
> lief am 04.12.2026 technisch gegen REW; der fachliche Test von Stufe 4 (echtes Nah/Fern-Paar) steht aus. Tests (Stand 14.12.2026): 506 bestanden, Ruff ohne Befunde (CI Ubuntu und Windows).
>
> **Hinweis:** Noch nicht mit echten Messdaten fachlich validiert (geplant ab April 2027). Ergebnisse bis dahin nur als Orientierung verwenden.

## English summary

Standalone tool that evaluates distortion measurements from
[Room EQ Wizard (REW)](https://www.roomeqwizard.com/): THD, harmonics H2–H9, harmonic profile,
noise and fundamental level over frequency. It reads exported measurement files or talks to the
local REW API (read-only, `GET` on 127.0.0.1 only). No runtime dependencies (Python 3.12+,
standard library only).

- **Quality rating and comparison** of several measurements: `python -m rew_distortion.compare`
- **Measurement-chain check** (near/far distance test, flags e.g. `FUNDAMENTAL_DIP_ARTIFACT`):
  `python -m rew_distortion.chain_check --near DIR --far DIR --out DIR`
- **Live check** of measurements in a running REW: `python -m rew_distortion.live_check --uuid UUID --out DIR`

Install: `python -m pip install git+https://github.com/Klaus-ctrl-prog/rew-distortion-analyzer`

Scope: only `THD vs frequency with stimulus sine sweep` measurements; no IMD, compression,
stepped or RTA data. Tests prove correct interpretation of REW data, not absolute measurement
accuracy. **Not yet validated against real measurements** (planned from April 2027).
Documentation and specification are in German. MIT licensed.

## Übertragungsfehler beim Abruf

Bei einer vorzeitig beendeten HTTP-Antwort mit `Content-Length` bricht das Programm den
Abruf mit `API_UNAVAILABLE` ab. Das gilt auch für gültiges JSON und Fehlerantworten.
Bei einer Übertragung ohne Längenangabe und ohne Blockrahmen lässt sich ein vorzeitiges
Verbindungsende allein am Datenstrom nicht erkennen.

## Umfang (Stufe 1)

- THD, Harmonische H2–H9, Harmonischenprofil, Noise und Fundamentalpegel über der Frequenz
- nur REW-Messungen vom Typ `THD vs frequency with stimulus sine sweep`
- nur lesender Zugriff auf die REW-API (`GET`)
- Qualitätsbewertung und Vergleich zwischen Messungen

Nicht enthalten: Kompression, IMD, Stepped- und RTA-Daten, Spannungs-/Leistungsangaben,
schreibende API-Aufrufe und Subscriptions. Details: [Spezifikation §1](docs/SPECIFICATION.md#1-umfang-und-aussagegrenze).

**Aussagegrenze:** Die Tests belegen die korrekte Interpretation und Reproduktion der
REW-Daten, nicht die absolute physikalische Messgenauigkeit.

## Kommandozeile

Installation (ohne Laufzeit-Abhängigkeiten): `python -m pip install -e .` im Repository-Wurzelverzeichnis;
danach starten die Module aus jedem Verzeichnis, nicht nur aus `src/`.

- Vergleich mehrerer Messungen (Stufe 3): `python -m rew_distortion.compare` – Messungsverzeichnisse
  oder REW-UUIDs (nur `GET` auf 127.0.0.1); Ausgabe JSON und Markdown.
- Messketten-Prüfung (Stufe 4): `python -m rew_distortion.chain_check --near DIR --far DIR --out DIR`
  oder `--near-uuid/--far-uuid`; Ausgabe `messkette.json` und `messkette.md`. Messablauf:
  [Spezifikation §13](docs/SPECIFICATION.md).
- Live-Zusatzprüfung (Stufe 3d): `python -m rew_distortion.live_check --uuid UUID [--uuid …] [--settings] --out DIR`;
  nur `GET` auf 127.0.0.1, Ausgabe `live_check.json` ([Spezifikation §14](docs/SPECIFICATION.md)).

## Projektgrenze

Vollständig eigenständig. Keine gemeinsame Architektur, kein gemeinsamer Code, keine
gemeinsamen Abhängigkeiten und keine gemeinsame Projektstruktur mit anderen Projekten
(insbesondere Spatial-Analyzer).

## Struktur

```
docs/
  SPECIFICATION.md   Spezifikation 1.4 freigegeben, §12-§13 (Version 1.5) nicht freigegeben
  DECISIONS.md       Festlegungen und Freigaben
src/rew_distortion/
  parsers/           REW-Antworten (Version, Messungsliste, Distortion)
  sources/           Datei-Loader, GET-Adapter, Zusammenbau
  validation/        Konsistenz- und Toleranzprüfung
  quality/           Qualitätsregeln
  analysis.py, report.py         Stufe 1
  band_stats.py, multi.py, compare.py   Stufe 3 (Vergleich, Kommandozeile)
  chain_check.py     Stufe 4 (Messketten-Prüfung, Kommandozeile)
  live_check.py      Stufe 3d (dBr-Gegenprobe, Messketten-Momentaufnahme, Kommandozeile)
  provenance.py      Herkunftsangaben
tests/               Tests; tests/fixtures/ REW-Rohantworten des Erfassungslaufs
```

Datenfluss laut Spezifikation §7: Quelle (`sources`) → `parsers` → Modell → `validation`/`quality`
→ `analysis` → `report`.

## Arbeitsregeln

Siehe [CLAUDE.md](CLAUDE.md). Kurz: keine REW-Abfragen, Messungen, Fixtures oder
Implementierung ohne ausdrücklichen Auftrag; offene Punkte (Spezifikation §9) bleiben OFFEN.

## Lizenz

MIT, siehe [LICENSE](LICENSE).
