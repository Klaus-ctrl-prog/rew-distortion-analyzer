# Festlegungen und Freigaben

Chronologisch. Offene fachliche Punkte stehen in [SPECIFICATION.md §9](SPECIFICATION.md#9-risiken-und-offene-punkte).

| Datum | Thema | Festlegung |
|---|---|---|
| 27.11.2026 | Umfang Stufe 1 | Nur THD/Harmonische über der Frequenz aus Sweep-Messungen. Kompression zurückgestellt, da keine Stepped-Pegelreihen vorliegen. |
| 27.11.2026 | Toleranzen | Schranke B(x) = Quantum(x)/2 + 1,2·10⁻⁴·x für THD, Hn und Noise; Laufzeithinweis bei 2·B(T). |
| 27.11.2026 | P1 | THD-Regressionswert exakt 0,958091 (± 1·10⁻⁶), nicht 0,958. |
| 27.11.2026 | P6 | `NOISE_LIMITED` ausschließlich als Hinweis, ohne Ausschlusswirkung; Schwelle 20 dB bleibt OFFEN. Berichtskopf mit Anzahl und Anteil betroffener Punkte. |
| 27.11.2026 | C1 | Kalibrierfelder in `SourceInfo` optional; Fehlen über `NO_CALIBRATION`. |
| 27.11.2026 | C2 | SPL-Testgrenze 0,0015 dB (abgeleitet aus drei Rundungen). |
| 27.11.2026 | C3 | Kein Hinweis `FETCH_NOT_ATOMIC`; beide Abrufzeitpunkte werden gespeichert. |
| 27.11.2026 | C4 | `share_H2` wird bei S = {2} mitunterdrückt. |
| 27.11.2026 | Spezifikation 1.3 | FREIGEGEBEN, ausschließlich als Grundlage für die weitere Projektplanung. Offene Punkte bleiben OFFEN. |
| 27.11.2026 | Ablageort | Eigenes Repository lokal unter Projects\rew-distortion-analyzer, außerhalb von OneDrive; privates GitHub-Repository `rew-distortion-analyzer`, Paketname `rew_distortion`. |

## Technische Maßnahmen (keine Projektentscheidungen)

| Datum | Maßnahme | Grund |
|---|---|---|
| 27.11.2026 | `tests/fixtures/**` per `.gitattributes` als Binärdaten geschützt | systemweit `core.autocrlf=true`; Schutz der Rohbytes für `raw_sha256` (Spezifikation §3, §8.1) |

## Noch nicht freigegeben

Implementierung, Codeänderungen, Python-Umgebung und Abhängigkeiten, REW-Abfragen,
Messungen, Fixture-Erstellung, Commits/Pushes.
