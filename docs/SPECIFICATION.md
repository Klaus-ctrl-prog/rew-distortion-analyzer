# Spezifikation REW-Verzerrungsanalysator – Stufe 1: THD und Harmonische über der Frequenz

| | |
|---|---|
| Version | **1.4** |
| Status | **FREIGEGEBEN (28.11.2026).** Stufe 1 (Analyse), Stufe 2a (lokaler Datei-Loader) und Stufe 2b (Live-GET-Adapter) sind umgesetzt; Stufe 3a ist in §12 als umgesetzt markiert, aber noch nicht Teil der freigegebenen Version 1.4. Ein Live-Test gegen REW wurde nur mit GET auf 127.0.0.1 durchgeführt. Offene Punkte (§9) bleiben OFFEN. |
| Stand | 28.11.2026 |
| Datengrundlage | REW 5.40 Beta 135, API 0.9.8. 9 reale Sweep-Messungen (1 × REW 5.40 beta 115, 8 × REW 5.20.13), abgefragt mit ppo = 3: 270 Zeilen, davon 251 mit Harmonischen und 19 ohne Harmonische (`NO_HARMONICS`); 1715 Hn-Werte, 270 Noise-Werte. Zählwerte bestätigt durch den Erfassungslauf `capture_20261127T112555906373Z` (Rohbytes lokal außerhalb des Repositorys, siehe §8.1, DECISIONS.md). |
| Kennzeichnung | **BESTÄTIGT** an diesen Daten nachgewiesen · **ABGELEITET** aus nachgewiesenen Daten oder Theorie gefolgert · **OFFEN** nicht belegt · **FESTLEGUNG** Projektleiter-Entscheidung bzw. Projektregel, keine Messaussage |
| Projektgrenze | Vollständig eigenständiges Projekt; keine gemeinsame Architektur, kein gemeinsamer Code, keine gemeinsamen Abhängigkeiten oder Projektstruktur mit Spatial-Analyzer (FESTLEGUNG). |

## 1. Umfang und Aussagegrenze

**Enthalten:** THD, Harmonische H2–H9 einzeln, Harmonischenprofil, Noise und Fundamentalpegel über der Frequenz; Qualitätsbewertung; Vergleich zwischen Messungen.
**Nicht enthalten:** Kompression (keine Pegelreihen), IMD, Stepped-/RTA-Daten, Spannungs-/Leistungsangaben, POST/PUT/DELETE, Subscriptions.

**Aussagegrenze (FESTLEGUNG):** Stufe 1 interpretiert und reproduziert REW-Daten. Alle Tests (§8) belegen ausschließlich die **korrekte Interpretation und Reproduktion der REW-Daten**, **nicht** die absolute physikalische Messgenauigkeit (ob REWs Werte die tatsächliche Verzerrung der Messkette richtig wiedergeben). Ein solcher Nachweis erfordert eine unabhängige Referenz mit bekannter Verzerrung und ist nicht Teil von Stufe 1.

## 2. API-Vertrag

| Endpunkt | Nutzung | Status |
|---|---|---|
| `GET /version` | Provenienz (`message`) | BESTÄTIGT |
| `GET /measurements` | Map `index → MeasurementSummary`; **nur `uuid`** wird verwendet | BESTÄTIGT |
| `GET /measurements/{uuid}` | Provenienz pro Messung | BESTÄTIGT |
| `GET /measurements/{uuid}/distortion?unit=dBFS&ppo=3` | Hauptdaten | BESTÄTIGT |
| `GET /measurements/{uuid}/distortion?unit=percent&ppo=3` | Gegenprobe; Frequenzen nach dem Parsen exakt gleich, Zeilenlängen identisch zur dBFS-Abfrage; ohne `unit` identisch mit `percent` | BESTÄTIGT |
| Fehler | HTTP 404 mit `{"message": …}` → `MEASUREMENT_NOT_FOUND` | BESTÄTIGT |

**Rohantworten:** REW liefert JSON eingerückt formatiert (BESTÄTIGT, in GET-Ausgaben beobachtet). Maßgeblich für die Provenienz sind daher ausschließlich die empfangenen Bytes (§3 `RawResponse`).

**ppo (FESTLEGUNG):** Alle Nachweise, Toleranzen und Fixtures beruhen auf **ppo = 3**. Andere Werte sind abfragbar, gelten aber als ungeprüft (`PPO_UNVERIFIED`, §6). Für ppo = 12 ist nur die Struktur belegt (Zeilen-Array, 132 Zeilen; BESTÄTIGT).

**Antwortformat (BESTÄTIGT; weicht von `doc.json` ab, das `data` als flaches `number[]` beschreibt):**

```
{ "measurement": <Titel, keine ID>,
  "type": "THD vs frequency with stimulus sine sweep",
  "columnHeaders": [ … siehe §2.1 … ],
  "data": [[f, Fund, THD, Noise, H2, …], …] }      ← Zeilen-Array, Zeilenlänge 4–12
```

### 2.1 Spaltenköpfe (wörtlich, je Einheit genau eine Variante, BESTÄTIGT)

| Abfrage | `columnHeaders` (12 Einträge) |
|---|---|
| `unit=dBFS` | `"Freq (Hz)", "Fundamental (dBFS)", "THD (dBFS)", "Noise (dBFS)", "H2 (dBFS)", "H3 (dBFS)", "H4 (dBFS)", "H5 (dBFS)", "H6 (dBFS)", "H7 (dBFS)", "H8 (dBFS)", "H9 (dBFS)"` |
| `unit=percent` | `"Freq (Hz)", "Fundamental (dB)", "THD (%)", "Noise (%)", "H2 (%)", "H3 (%)", "H4 (%)", "H5 (%)", "H6 (%)", "H7 (%)", "H8 (%)", "H9 (%)"` |

Bei `unit=percent` ist das Fundamental in `dB`, kein Prozentwert.

## 3. Datenmodell

| Objekt | Felder | Pflicht |
|---|---|---|
| `RawResponse` | `request_path` (inkl. Query), `source_kind` (`rew_api` | `file`), `http_status` (int bei `rew_api`, bei `file` leer), `fetched_at_utc` (ISO 8601; bei `rew_api` Zeitpunkt des vollständigen Empfangs, bei `file` Zeitpunkt des Einlesens), `byte_length`, `raw_bytes`, `raw_sha256` (SHA-256 über `raw_bytes` = **unverändert empfangene Antwortbytes**, vor JSON-Parsing) | alle (FESTLEGUNG) |
| `SourceInfo` | Verweise `raw_version`, `raw_measurement_list` (kann von mehreren Messungen geteilt werden), `raw_summary`, `raw_distortion_dbfs`, `raw_distortion_pct` (je `RawResponse`); `api_version`, `rew_version`, `sample_rate`, `start_freq`, `end_freq`, `date`, `ppo`, `mic_cal_path`, `soundcard_cal_path`, `spl_offset_db`, `timing_reference`, `signal_to_noise_db` | **Pflicht:** alle fünf Verweise, `api_version`, `rew_version`, `sample_rate`, `start_freq`, `end_freq`, `date`, `ppo`. **Optional (FESTLEGUNG, C1):** `mic_cal_path`, `soundcard_cal_path`, `spl_offset_db`, `timing_reference`, `signal_to_noise_db`; Fehlen wird über §6 behandelt. `signal_to_noise_db` fehlt bei REW 5.20.13 (BESTÄTIGT); übrige optionale Felder bei allen 9 Messungen vorhanden (BESTÄTIGT). Kein eigener Zeitpunkt, kein eigener Hash. |
| `UserInput` | `spl_calibration_confirmed` (bool, Standard `false`), je `uuid` durch Nutzer/Projektleiter gesetzt, nicht aus REW; Eingabeweg wird in der Implementierung festgelegt | Pflicht mit Standardwert (FESTLEGUNG) |
| `MeasurementRef` | `uuid` (Zugriffsschlüssel der Abrufsitzung, keine dauerhafte Identität, FESTLEGUNG 13.12.2026); `title`, `notes` nur Anzeige | `uuid` je Sitzung; dauerhaft `identity.durable_identity` |
| `DistortionPoint` | `freq_hz`, `fund_dbfs`, `noise_dbfs`, `rew_thd_pct`, `rew_noise_pct`, `rew_thd_dbfs_raw` (nur Diagnose), `harmonics: {n: dbfs}` und `rew_harmonics_pct: {n: pct}` nur für tatsächlich gelieferte n, `thd_pct` (eigen), `thd_harmonic_count`, `profile` (§5.3), `quality_flags` | **Pflicht:** `freq_hz`, `fund_dbfs`, `noise_dbfs`, `rew_thd_pct`, `rew_noise_pct`, `rew_thd_dbfs_raw` (erste 4 Spalten, in jeder Zeile vorhanden; BESTÄTIGT). `thd_pct` und `profile` nur ohne `NO_HARMONICS` (§5.2). |
| `DistortionCurve` | `ref`, `source`, `points` (Frequenz streng steigend), `quality_flags` | alle |

Die beiden Distortion-Abfragen sind nicht atomar; beide Zeitpunkte werden über ihre `RawResponse` gespeichert. Ein eigener Hinweis hierfür ist bewusst nicht vorgesehen (FESTLEGUNG, C3). Ob beide Abfragen denselben Messungsstand zeigen, ist OFFEN (§9).

## 4. Parser-Regeln

1. `type` muss exakt `"THD vs frequency with stimulus sine sweep"` sein, sonst `UNSUPPORTED_TYPE`.
2. `columnHeaders` muss **wörtlich** der Variante aus §2.1 für die angefragte Einheit entsprechen, sonst `UNEXPECTED_HEADERS`.
3. Jede Zeile ist ein Array mit 4 bis 12 endlichen Zahlen; Positionszuordnung; fehlende Harmonische am Zeilenende = „nicht gemessen“, **nicht 0**. Flaches Zahlenarray → `INVALID_DATA_LAYOUT`.
   3a. `freq_hz > 0`, sonst `INVALID_VALUE` (FESTLEGUNG; beobachtete Minima 10 Hz bzw. 20 Hz, BESTÄTIGT).
   3b. Bei `unit=percent` gilt für `THD (%)`, `Noise (%)`, `H2 (%)`…`H9 (%)`: Wert ≥ 0, sonst `INVALID_VALUE`. `Fundamental (dB)` ist ausgenommen (FESTLEGUNG; kein negativer Prozentwert beobachtet, BESTÄTIGT).
4. Frequenzen streng steigend. dBFS- und Prozentabfrage müssen identische Zeilenlängen und **exakt gleiche Frequenzen** haben, sonst `UNIT_MISMATCH`. Verglichen werden die **nach dem JSON-Parsen** erhaltenen Gleitkommawerte ohne Toleranz; unterschiedliche Schreibweisen desselben Wertes (z. B. `1000` und `1000.0`) gelten als gleich, jeder abweichende geparste Wert als ungleich. Exaktheit an allen 9 Messungen BESTÄTIGT.
5. `measurement` wird nie zur Zuordnung verwendet.

Keine Plausibilitätsgrenze für dBFS-Werte über „endlich“ hinaus (OFFEN, §9).

**Parser-Fehler** (`UNSUPPORTED_TYPE`, `UNEXPECTED_HEADERS`, `INVALID_DATA_LAYOUT`, `INVALID_VALUE`, `UNIT_MISMATCH`, `MEASUREMENT_NOT_FOUND`) brechen den Import der betroffenen Messung ab; sie sind keine Qualitätsregeln im Sinne von §6.

## 5. Analyseformeln

Alle relativen Größen werden **ausschließlich aus dBFS-Werten** gebildet, nie aus gerundeten REW-Prozentwerten.

| Größe | Formel | Nachweis (ppo = 3, im Speicher) |
|---|---|---|
| Amplitudenverhältnis | `a_n = 10^((Hn_dbfs − fund_dbfs)/20)`, n ∈ S | Grundlage aller folgenden Größen |
| Hn relativ | `Hn_pct = 100·a_n` | 1715 Werte; max \|Diff.\| 0,058378 pp; max Diff./B 0,994840 (BESTÄTIGT) |
| Noise relativ | `Noise_pct = 100·10^((noise_dbfs − fund_dbfs)/20)` | 270 Werte; max \|Diff.\| 0,055574 pp; max Diff./B 0,992611 (BESTÄTIGT) |
| THD (eigen) | `THD_pct = 100·sqrt(Σ_{n∈S} a_n²)`; `THD_dB = 20·log10(THD_pct/100)` | 251 Zeilen; max Diff./B 0,958091; absolut ≤ 0,053 pp (BESTÄTIGT) |
| REW-THD-Spalte dBFS | **nicht verwenden**; nur `rew_thd_dbfs_raw` zur Diagnose (§6 `REW_THD_DBFS_INCONSISTENT`) | konsistent bei 2/9 (≤ 0,182 dB), fehlerhaft bei 7/9 (≥ 58,466 dB) (BESTÄTIGT); Ursache der großen Abweichung ABGELEITET (Auswahlzustand in REW, §9 Nr. 1), der Restabweichung OFFEN |
| Fundamental SPL | `fund_spl = fund_dbfs + spl_offset_db − 20·log10(√2)` (= 3,0103 dB) | Übereinstimmung mit REW `Fundamental (dB)` −0,0007 … +0,0003 dB (BESTÄTIGT); Deutung als Spitzen-/Effektivwert ABGELEITET. Ausgabe nur ohne `NO_CALIBRATION` und `CALIBRATION_UNCONFIRMED` (§6). |

**S** = Menge der in der Zeile gelieferten Harmonischen; da Harmonische nur am Zeilenende fehlen, gilt immer S = {2, …, k} mit 2 ≤ k ≤ 9 (BESTÄTIGT). `thd_harmonic_count` = \|S\| = k − 1 wird immer mitgeführt.

**THD-Zusammensetzung:** BESTÄTIGT ist, dass die REW-THD in Prozent in allen 251 Zeilen innerhalb B(T) mit `100·sqrt(Σ_{n∈S} a_n²)` übereinstimmt. ABGELEITET ist daraus, dass die REW-THD in Prozent nur die Komponenten aus S enthält. Für die REW-THD in dBFS gilt diese Ableitung wegen der Restabweichung bis 0,182 dB nicht (OFFEN, §9).

### 5.1 Toleranzschranke B(x)

**B(x) = Quantum(x) / 2 + 1,2·10⁻⁴ · x**

x = **von REW gelieferter Prozentwert** der jeweiligen Größe (`THD (%)`, `Hn (%)`, `Noise (%)`). „B(T)“ bezeichnet B angewendet auf T = `THD (%)`.

| Intervall von x (in %) | Quantum(x) |
|---|---|
| 10 ≤ x | 0,1 |
| 1 ≤ x < 10 | 0,01 |
| 0,01 ≤ x < 1 | 0,001 |
| 0 < x < 0,01 | 0,0001 |
| x = 0 | keine Toleranzprüfung (THD: vorher `NO_HARMONICS`; Hn, Noise: nicht beobachtet) |

Quantum wird immer aus dem REW-Wert bestimmt, nie aus dem eigenen Wert.

**Begründung (ABGELEITET):** Hn- und Noise-Prozentwerte hängen nur vom Verhältnis zum Fundamental ab; beide dBFS-Werte sind auf ±0,0005 dB gerundet → Verhältnis ±0,001 dB → ≤ 1,151·10⁻⁴ relativ (abgedeckt durch 1,2·10⁻⁴). Die THD als RSS überschreitet den größten relativen Einzelfehler nicht. Hinzu kommt REWs Anzeigerundung ≤ Quantum/2. Voraussetzung: REW bildet die Prozentwerte aus ungerundeten internen Werten (OFFEN, §9). Alle REW-Prozentwerte der 9 Messungen liegen ohne Ausnahme auf dem Quantum-Raster (BESTÄTIGT); die Regel selbst ist daraus abgeleitet (ABGELEITET).

### 5.2 Sonderfall NO_HARMONICS (BESTÄTIGT, unverändert)

Zeile mit genau 4 Werten: keine Harmonischen; REW meldet THD = `0.0` dBFS bzw. `0.0` % als Ersatzwert. Es gibt keine eigene THD (`thd_pct` entfällt), kein Profil, keine THD-Toleranzprüfung und keine `REW_THD_DBFS_INCONSISTENT`-Prüfung. Noise-Prüfung und `NOISE_LIMITED` gelten weiterhin. Keine Zeile mit Harmonischen hat REW-THD = 0 (BESTÄTIGT).

### 5.3 Harmonischenprofil (Definitionen: FESTLEGUNG)

Nur für Zeilen ohne `NO_HARMONICS`. Mit `a_n` und S aus §5:

```
P         = Σ_{n∈S} a_n²                        (= THD² linear)
share_n   = a_n² / P                            (Leistungsanteil von Hn, n ∈ S)
share_H2  = share_2                             (nur wenn 3 ∈ S)
share_H3  = share_3                             (nur wenn 3 ∈ S)
even      = Σ_{n∈S, n gerade}   a_n² / P        (nur wenn 3 ∈ S)
odd       = Σ_{n∈S, n ungerade} a_n² / P        (nur wenn 3 ∈ S)
H2_H3_db  = H2_dbfs − H3_dbfs                   (nur wenn 3 ∈ S)
profile_set = S                                 (immer)
```

- Σ share_n = 1 und even + odd = 1 (ABGELEITET, mathematisch).
- **Fehlende H3 (S = {2}):** `share_H2`, `share_H3`, `even`, `odd`, `H2_H3_db` werden nicht gebildet; nur `profile_set` bleibt; `PROFILE_INCOMPLETE` (§6). `share_H2` wird mitunterdrückt, da es bei S = {2} trivial 1 wäre (FESTLEGUNG, C4).
- **Vergleich zweier Profile** mit `profile_set` S₁, S₂: Anteile werden auf der gemeinsamen Menge **S∩ = S₁ ∩ S₂** aus den `a_n` **neu berechnet**; gespeicherte Anteile verschiedener Mengen werden nie direkt verglichen. Bei S₁ ≠ S₂ zusätzlich `HARMONIC_SET_MISMATCH`. Ist S∩ = {2}, entfallen die Größen wie bei `PROFILE_INCOMPLETE`.
- **THD-Vergleich:** ebenfalls auf S∩ neu berechnet (`100·sqrt(Σ_{n∈S∩} a_n²)`).
- `HARMONIC_BELOW_NOISE` ändert das Profil nicht.

## 6. Qualitätsregeln

**Grundsatz:** Ein Ersatzwert wird nie ausgegeben. Wirkungsarten:

| Wirkung | Bedeutung |
|---|---|
| **Wertunterdrückung** | Ein bestimmter Wert wird nicht gebildet bzw. nicht ausgegeben; andere Werte desselben Punkts bzw. derselben Messung bleiben erhalten. |
| **Vergleichseingrenzung** | Ein Vergleich wird nur über die gemeinsame Basis geführt und dort neu berechnet; Einzelwerte werden nicht verändert. |
| **Hinweis** | Wird am Punkt, an der Messung oder am Vergleich angezeigt. Keine Ausschlusswirkung auf Datenbestand und zulässige Vergleiche, keine Wertänderung. |

| Code | Bedingung | Ebene | Wirkung | Status |
|---|---|---|---|---|
| `NO_HARMONICS` | Zeilenlänge 4 (§5.2) | Punkt | Wertunterdrückung: keine THD, kein Profil | BESTÄTIGT |
| `PROFILE_INCOMPLETE` | S = {2} bzw. S∩ = {2} im Vergleich | Punkt / Vergleich | Wertunterdrückung `share_H2`, `share_H3`, `even`, `odd`, `H2_H3_db` (§5.3) | FESTLEGUNG |
| `NOISE_LIMITED` | `noise_dbfs ≥ fund_dbfs − 20 dB` | Punkt | Hinweis; zusätzlich Berichtsdarstellung nach §6.1 | Beobachtung „Noise über Fundamental“ BESTÄTIGT; Wirkung FESTLEGUNG (P6); **Schwelle 20 dB OFFEN** (Arbeitsannahme) |
| `HARMONIC_BELOW_NOISE` | `Hn_dbfs ≤ noise_dbfs` | Harmonische | Hinweis | Aussagekraft **OFFEN** (Bedeutung von Noise) |
| `REW_THD_INCONSISTENT` | \|THD_eigen − T\| > 2·B(T); nur ohne `NO_HARMONICS` | Punkt | Hinweis; eigene THD bleibt maßgeblich; zwischen B(T) und 2·B(T) nur Diagnoseeintrag | B ABGELEITET; **Faktor 2 OFFEN** |
| `REW_THD_DBFS_INCONSISTENT` | \|10·log10(Σ_{n∈S} 10^(Hn_dbfs/10)) − rew_thd_dbfs_raw\| > 1 dB; nur ohne `NO_HARMONICS` | Punkt | Hinweis (Diagnose) | Trennung der 9 Messungen BESTÄTIGT (≤ 0,182 dB vs. ≥ 58,466 dB); **Schwelle 1 dB = FESTLEGUNG** (Reserve, nicht hergeleitet); Ursache der Restabweichung bis 0,182 dB **OFFEN** |
| `NO_CALIBRATION` | `mic_cal_path` fehlt oder ist „No cal file“, **oder** `spl_offset_db` fehlt bzw. ist nicht endlich | Messung | Wertunterdrückung: keine SPL-Ausgabe | FESTLEGUNG |
| `CALIBRATION_UNCONFIRMED` | kein `NO_CALIBRATION`, aber `UserInput.spl_calibration_confirmed = false` | Messung | Wertunterdrückung: keine SPL-Ausgabe; Hinweis | FESTLEGUNG; Gültigkeit der Kalibrierung bleibt **OFFEN** |
| `PPO_UNVERIFIED` | Abfrage mit ppo ≠ 3 | Messung | Hinweis „Toleranzen und Raster ungeprüft“ | FESTLEGUNG |
| `REW_PRE_540` | `rew_version` erkennbar älter als 5.40 (§14.3; Version 1.5) | Messung | Hinweis „Hochton-Klirr nicht direkt mit 5.40 vergleichbar“; sperrt nichts | FESTLEGUNG |
| `REW_VERSION_UNKNOWN` | `rew_version` fehlt oder unbekannte Schreibweise (§14.3; Version 1.5) | Messung | Hinweis „Version unbekannt, 5.40 nicht belegt“; sperrt nichts | FESTLEGUNG |
| `GRID_MISMATCH` | unterschiedliches Frequenzraster | Vergleich | Vergleichseingrenzung auf gemeinsame Frequenzen | Raster-Unterschiede BESTÄTIGT |
| `HARMONIC_SET_MISMATCH` | verschiedene Harmonischenmengen bei gleicher Frequenz | Vergleich | Vergleichseingrenzung: THD und Profil auf S∩ neu berechnet (§5.3) | BESTÄTIGT |
| `VERSION_MIX` | Messungen aus verschiedenen REW-Versionen | Vergleich | Hinweis | FESTLEGUNG |
| `DUPLICATE_TITLE` | gleiche Titel | Messung | Hinweis; UUID entscheidet | BESTÄTIGT |

`NO_CALIBRATION` und `CALIBRATION_UNCONFIRMED` betreffen **nur** die SPL-Ausgabe; relative Größen (THD, Hn %, Noise %, Profil) bleiben unberührt. Ob die Mikrofonkalibrierung diese relativen Größen in REW beeinflusst, ist OFFEN (§9).

### 6.1 Berichtsdarstellung NOISE_LIMITED (FESTLEGUNG)

Ohne Änderung an P6 (keine Ausschlusswirkung, keine Wertänderung):

| Ebene | Angabe im Berichtskopf |
|---|---|
| je Kurve | `n_noise_limited` = Anzahl Punkte der Kurve mit `NOISE_LIMITED`; `share_noise_limited` = n_noise_limited / Anzahl aller Punkte der Kurve (einschließlich `NO_HARMONICS`-Punkten), in % mit einer Nachkommastelle |
| je Vergleich | `n_noise_limited` = Anzahl der gemeinsamen Frequenzen (nach `GRID_MISMATCH`), an denen **mindestens eine** der verglichenen Kurven `NOISE_LIMITED` trägt; `share_noise_limited` = n_noise_limited / Anzahl gemeinsamer Frequenzen, in % mit einer Nachkommastelle |

`report` (§7) gibt außerdem jeden Hinweis zusammen mit dem betroffenen Wert aus.

## 7. Architektur

**Stufe 2a (FESTLEGUNG; Einzelheiten in `docs/DECISIONS.md`):** `file_loader` liest ein Messungsverzeichnis mit `manifest.json` (Schlüssel `uuid` und `responses`, je Rolle `file`; keine Schema-Version, kein Pfadfeld) und erzeugt fünf `RawResponse` mit `source_kind="file"`. Die Endpunktpfade sind fest (§2) und werden aus der UUID gebildet; das Manifest kann sie nicht überschreiben. Mehrere Rollen dürfen auf dieselbe Datei verweisen. Größen: Manifest 1 MiB, je Antwort 5 MiB, gesamt 25 MiB inklusive Manifest. Symlinks und Junctions ergeben `FILE_NOT_REGULAR`; unzulässige Dateinamen ergeben `FILE_PATH_REJECTED`. Fehlerpriorität: Manifest, Namen, Antwortdateien, Parser, `UUID_MISMATCH`. `assemble` prüft die festen Pfade von `version` und `measurement_list` und ist für beide Quellen gemeinsam. `check_http_status` gilt nur für `rew_api`. `ppo=3` ist für den Dateiimport verbindlich.

**Stufe 2b (FESTLEGUNG; `api_adapter` = `sources/rew_api.py`):** Ausschließlich `GET` auf `127.0.0.1`, Port Standard 4735 (als Parameter), Timeout 10 s, Proxys abgeschaltet. Weiterleitungen (auch 3xx ohne Location) ergeben `API_REDIRECT_REJECTED`. Verbindungsfehler, Timeout und Abbrüche beim Lesen ergeben `API_UNAVAILABLE` ohne URL in der Meldung. Antworten sind je 5 MiB begrenzt (`FILE_TOO_LARGE`). Die Statusprüfung (§2) läuft vor dem Parsen. Danach gilt `assemble` wie bei der Dateiquelle.

`api_adapter` (nur GET, Timeout; erzeugt je Antwort ein `RawResponse` mit Bytes, Zeitpunkt, SHA-256) → `parser` (§4) → `model` (unveränderliche Objekte, §3) → `quality` (§6, vor jeder Analyse; setzt `quality_flags`) → `analysis` (reine Funktionen §5, u. a. `rew_percent_quantum(x)`, `tolerance_bound(x)` = B(x), `harmonic_profile(a, S)`, Neuberechnung auf S∩; berücksichtigt nur Wertunterdrückung und Vergleichseingrenzung, nie Hinweise) → `report` (jede Zahl mit Qualitätsstatus, Hinweisen, `thd_harmonic_count`, `profile_set`, Provenienz; Kopfangaben nach §6.1).

Eigenständiges Projekt ohne gemeinsamen Code, Abhängigkeiten oder Struktur mit Spatial-Analyzer.

## 8. Tests

**Aussagegrenze (§1):** Die Sollwerte stammen von REW selbst. Die Tests belegen die korrekte Interpretation und Reproduktion der REW-Daten, nicht die absolute physikalische Messgenauigkeit.

### 8.1 Fixtures

- Inhalt: `raw_bytes` jeder `RawResponse` der 9 Messungen (`/version`, `/measurements`, Summary, Distortion dBFS und Prozent, ppo = 3) mit `fetched_at_utc` und `raw_sha256`.
- **Stand: lokal erfasst; 19 Git-Kandidaten nach `tests/fixtures/` übernommen (siehe DECISIONS.md).** Der Erfassungslauf `capture_20261127T112555906373Z` hat 29 von 29 Antworten außerhalb des Repositorys gesichert und verifiziert. Zählwerte und Regressionswerte sind daraus reproduziert (§9 Nr. 10).
- Für veröffentlichte Fixtures werden die Pfadfelder (`containingFilePath`, `micCalPath`, `soundcardCalPath`) getrennt anonymisiert; `raw_sha256` bleibt der Hash der unveränderten Rohbytes. Distortion-Antworten enthalten keine Pfadfelder (BESTÄTIGT), bleiben unverändert und ihr Hash ist auch aus veröffentlichten Fixtures prüfbar; Summary-Hashes sind nur mit den nicht veröffentlichten Rohbytes prüfbar.

### 8.2 Toleranz- und Regressionstests

Alle Regressionswerte sind **aus den gesicherten Rohbytes des Erfassungslaufs reproduziert** (Nachrechnung 27.11.2026, siehe §8.3 und DECISIONS.md). Bei künftigen Abweichungen wird die Ursache geklärt, bevor ein Wert geändert wird.

| Test | Erwartung |
|---|---|
| THD: jede Zeile ohne `NO_HARMONICS` (251 *) | \|THD_eigen − T\| ≤ B(T) |
| Hn: jeder Hn-Wert (1715 *) | \|Hn_eigen − Hn_REW\| ≤ B(Hn_REW) |
| Noise: jeder Noise-Wert (270 *) | \|Noise_eigen − Noise_REW\| ≤ B(Noise_REW) |
| Regression THD, alle Fixtures | max Diff./B = **0,958091** ± 1·10⁻⁶ (FESTLEGUNG P1; reproduziert) |
| Regression THD je Fixture | Werte §8.3, je ± 1·10⁻⁶ (reproduziert) |
| Regression Hn, alle Fixtures | **0,994840** ± 1·10⁻⁶ (reproduziert) |
| Regression Noise, alle Fixtures | **0,992611** ± 1·10⁻⁶ (reproduziert) |
| SPL-Formel vs. REW `Fundamental (dB)`, alle Zeilen | \|fund_spl − Fundamental (dB)\| ≤ **0,0015 dB** (FESTLEGUNG C2). Herleitung (ABGELEITET): drei auf je ±0,0005 dB gerundete Größen – `fund_dbfs`, `spl_offset_db`, REW-Ausgabe `Fundamental (dB)`. `spl_offset_db` liegt in allen 9 Messungen mit drei Nachkommastellen vor (126,627 bzw. 125,627; BESTÄTIGT); ob REW intern mit dem ungerundeten Offset rechnet, ist OFFEN. Beobachtet ≤ 0,0007 dB (BESTÄTIGT). Test prüft die Formel unabhängig von der Ausgabeunterdrückung. |
| `rew_percent_quantum` Intervallgrenzen | 0,0099 → 0,0001 · 0,01 → 0,001 · 0,999 → 0,001 · 1 → 0,01 · 9,99 → 0,01 · 10 → 0,1 |
| REW-Prozentwerte der Fixtures auf Quantum-Raster | 0 Abweichungen |

\* Anzahlen durch den Erfassungslauf bestätigt (270 / 251 / 1715 / 270; siehe DECISIONS.md).

Verletzung → Test schlägt fehl. Regressionswerte mit 6 Nachkommastellen, Prüfung ± 1·10⁻⁶; plattformbedingte Rechenunterschiede ~10⁻¹² (ABGELEITET).

### 8.3 Regressionswerte je Fixture (reproduziert aus den gesicherten Rohbytes, ppo = 3)

| Fixture | THD (Zeilen mit Harmonischen) | Hn (Werte) | Noise (Werte) |
|---|---|---|---|
| L+R Feb 2 | 0,888428 (27) | 0,982240 (187) | 0,942330 (30) |
| mt re | 0,953735 (28) | 0,990815 (191) | 0,776234 (30) |
| mt li | 0,917225 (28) | 0,965831 (191) | 0,927175 (30) |
| bass | 0,761020 (28) | 0,994840 (191) | 0,992611 (30) |
| 5 | 0,892416 (28) | 0,988072 (191) | 0,923973 (30) |
| 6 | 0,939187 (28) | 0,950377 (191) | 0,906426 (30) |
| ht li | 0,917631 (28) | 0,977866 (191) | 0,923506 (30) |
| ht re | 0,879119 (28) | 0,959021 (191) | 0,832241 (30) |
| 04.02.23 10:01 | 0,958091 (28) | 0,982332 (191) | 0,947104 (30) |
| **global** | **0,958091** | **0,994840** | **0,992611** |

Alle Werte sind aus den gesicherten Rohbytes nachgerechnet: THD je Zeile mit Harmonischen, Hn und Noise je Wert, jeweils als max. |Differenz| / B(REW-Wert). Die Hn- und Noise-Werte je Fixture schließen §9 Nr. 9.

### 8.4 Funktionale Tests

| Bereich | Test | Erwartung |
|---|---|---|
| Provenienz | `raw_sha256` jeder `RawResponse` | = SHA-256 über die gespeicherten `raw_bytes` |
| | `raw_bytes` mit verändertem Leerraum (gleiches JSON, andere Bytes) | anderer `raw_sha256` (Nachweis: Hash über Bytes, nicht über geparstes JSON) |
| | jede `RawResponse` | `request_path`, `source_kind`, `http_status` (gemäß `source_kind`), `fetched_at_utc`, `byte_length` (= Länge `raw_bytes`), `raw_sha256` vorhanden |
| Parser | `freq_hz ≤ 0` | `INVALID_VALUE` |
| | negativer Wert in `THD (%)`, `Noise (%)` oder `Hn (%)` | `INVALID_VALUE` |
| | negativer Wert in `Fundamental (dB)` | kein Fehler |
| | gleiche Frequenz, unterschiedliche Schreibweise (`1000` vs. `1000.0`) in beiden Abfragen | kein Fehler |
| | geparste Frequenzen verschieden (z. B. `1000.0` vs. `1000.0000000000001`) | `UNIT_MISMATCH` |
| | unterschiedliche Zeilenlänge bei gleicher Frequenz | `UNIT_MISMATCH` |
| | Spaltenköpfe abweichend von §2.1 | `UNEXPECTED_HEADERS` |
| | `data` als flaches Array | `INVALID_DATA_LAYOUT` |
| | unbekannter `type` | `UNSUPPORTED_TYPE` |
| | HTTP 404 | `MEASUREMENT_NOT_FOUND` |
| Datei-Quelle | `request_path` im Manifest | `INVALID_DATA_LAYOUT` |
| | Symlink oder Junction (Verzeichnis, Dateieintrag, `manifest.json`) | `FILE_NOT_REGULAR` |
| | Dateiname `CONIN$`, `a<b.json`, `a.json ` | `FILE_PATH_REJECTED` |
| | Fehlende Datei in früherer Rolle, ungültiger Name in späterer Rolle | `FILE_PATH_REJECTED` (Namen werden vorab geprüft) |
| | `ppo=3&ppo=3`, `ppo=3.5`, `ppo=03`, `ppo=3%20`, `ppo=%2B3` | `INVALID_VALUE` |
| | `ppo=3`, `PPO=3`, `ppo=%33` | akzeptiert |
| Analyse | Zeile mit Länge 4 | `NO_HARMONICS`; keine THD, kein Profil, keine THD-Prüfung; Noise-Prüfung läuft |
| | Profil jeder Zeile mit 3 ∈ S | \|Σ share_n − 1\| ≤ 1·10⁻¹² und \|even + odd − 1\| ≤ 1·10⁻¹² (ABGELEITET, Gleitkomma) |
| | Zeile mit S = {2} | `PROFILE_INCOMPLETE`; `share_H2`, `share_H3`, `even`, `odd`, `H2_H3_db` fehlen; `profile_set` = {2} |
| | Vergleich S₁ = {2..9} mit S₂ = {2..4} | Anteile und THD auf {2,3,4} neu berechnet; `HARMONIC_SET_MISMATCH` |
| Qualität | dBFS-THD-Spalte `mt li` | `REW_THD_DBFS_INCONSISTENT` an jeder Zeile ohne `NO_HARMONICS`; eigene THD verwendet |
| | dBFS-THD-Spalte `mt re`, `L+R Feb 2` | kein `REW_THD_DBFS_INCONSISTENT` |
| | Punkt mit `NOISE_LIMITED` (z. B. `bass` ab 800 Hz) | Hinweis gesetzt; Punkt und Werte bleiben unverändert im Datenbestand und in zulässigen Vergleichen |
| | Berichtskopf Kurve / Vergleich | `n_noise_limited` und `share_noise_limited` gemäß §6.1 |
| | `Hn_dbfs ≤ noise_dbfs` | nur Hinweis `HARMONIC_BELOW_NOISE` |
| | `micCalPath` = „No cal file“, `spl_offset_db` fehlend oder nicht endlich | `NO_CALIBRATION`, keine SPL-Ausgabe |
| | Pfad und Offset vorhanden, `spl_calibration_confirmed = false` (alle 9 Fixtures) | `CALIBRATION_UNCONFIRMED`, keine SPL-Ausgabe; relative Größen unverändert |
| | Pfad und Offset vorhanden, `spl_calibration_confirmed = true` | SPL-Ausgabe gemäß §5-Formel |
| | Abfrage mit ppo ≠ 3 | `PPO_UNVERIFIED` |
| | Vergleich 48 kHz vs. 44,1 kHz | `GRID_MISMATCH` bzw. `HARMONIC_SET_MISMATCH` |
| | fehlendes `signalToNoisedB` | gültig, Feld leer |

## 9. Risiken und offene Punkte

| # | Punkt | Priorität | Status |
|---|---|---|---|
| 1 | Ursache des REW-THD-dBFS-Fehlers (7/9 Messungen); Auftreten bei neuen Messungen | HOCH | Ursache **ABGELEITET** (Live-Prüfung 04.12.2026, 2 Eingriffe, [DECISIONS.md](DECISIONS.md)): Der Wert ist veraltet, bis die Messung in REW ausgewählt wurde; `unit=dBr` ist davon nicht betroffen. Auftreten bei neuen Messungen **OFFEN**; durch eigene THD und `REW_THD_DBFS_INCONSISTENT` abgefangen |
| 2 | Ursache der Restabweichung bis 0,182 dB in der dBFS-THD konsistenter Messungen | NIEDRIG | **OFFEN** |
| 3 | REW-Rundungsregel: Rundungsmodus, Verhalten an Dekadengrenzen (z. B. 9,995 → 10,0) | MITTEL | **OFFEN** |
| 4 | Annahme: REW bildet Prozentwerte aus ungerundeten internen Werten (Voraussetzung für B) | MITTEL | **OFFEN** (konsistent mit allen Daten) |
| 5 | Gültigkeitsbereich von B: belegt nur THD 0,071–215,7 %, Hn 0,0026–160,1 %, Noise 0,02–510,2 %, REW 5.20.13/5.40 beta 115, Sine Sweep, ppo = 3 | MITTEL | **OFFEN** |
| 6 | Faktor 2 der Laufzeitgrenze `REW_THD_INCONSISTENT` | NIEDRIG | **OFFEN** |
| 7 | 20-dB-Schwelle `NOISE_LIMITED` | NIEDRIG (nur Hinweis) | **OFFEN** |
| 8 | Bedeutung des REW-Noise-Werts; Aussagekraft von `NOISE_LIMITED` und `HARMONIC_BELOW_NOISE` | NIEDRIG (nur Hinweis) | **OFFEN** |
| 9 | Hn-/Noise-Regressionswerte je Fixture | NIEDRIG | **GESCHLOSSEN** (§8.3, reproduziert) |
| 10 | Zählwerte durch den Erfassungslauf bestätigt (270 / 251 / 1715 / 270). Regressionswerte §8.2/§8.3 aus den gesicherten Rohbytes reproduziert. Offen bleibt nur eine Beobachtung zur Zeilenzahl von `L+R Feb 2` (30 Zeilen ab 20 Hz im Erfassungslauf; eine frühere Auswertung nannte 33 ab 10 Hz). Ohne Einfluss auf Regressionswerte; Ursache ungeklärt (siehe DECISIONS.md). | NIEDRIG | **GESCHLOSSEN** (Restbeobachtung L+R Feb 2 OFFEN) |
| 11 | Ob `splOffsetdB` einer gültigen SPL-Kalibrierung der damaligen Messkette entspricht | MITTEL | **OFFEN** |
| 12 | Ob REW intern mit ungerundetem oder mit auf 0,001 dB gerundetem `splOffsetdB` rechnet | NIEDRIG | **OFFEN**; durch Schranke 0,0015 dB abgedeckt |
| 13 | Existenz und Identität der Kalibrierdatei aus `micCalPath` (Pfad verweist auf einen anderen Benutzerordner) | MITTEL | **OFFEN** |
| 14 | Ob REW die Mikrofonkalibrierung (Frequenzgangkorrektur) auf Harmonische und Noise anwendet und damit relative Größen beeinflusst | MITTEL | **OFFEN** |
| 15 | Ob beide Distortion-Abfragen bei laufender Bearbeitung in REW denselben Stand liefern (nicht atomar) | NIEDRIG | **OFFEN** |
| 16 | Plausibilitätsgrenze für dBFS-Werte | NIEDRIG | **OFFEN** (keine Datengrundlage) |
| 17 | THD-Zusammensetzung: REW-THD-% konsistent mit `sqrt(Σ_{n∈S} a_n²)` innerhalb B(T) (BESTÄTIGT); „nur Komponenten aus S“ ABGELEITET; Zusammensetzung der REW-THD in dBFS wegen Nr. 2 **OFFEN** | NIEDRIG | teilweise OFFEN |
| 18 | Interpolationsverfahren beim Raster (`ppo`) | MITTEL | **OFFEN** |
| 19 | Abschneideregel der Harmonischen | NIEDRIG | **OFFEN**; tatsächliche Zeilenlänge wird verwendet |
| 20 | Absolute physikalische Messgenauigkeit (Aussagegrenze §1); unabhängiger Referenznachweis nicht Teil von Stufe 1 | – | **OFFEN** (bewusst außerhalb des Umfangs) |
| 21 | Beta-API 0.9.8 | MITTEL | Version wird in der `RawResponse` von `/version` gespeichert |
| 22 | Kompression | – | ausdrücklich zurückgestellt |
| 23 | Ob `public_view` `request_path` ausgeben darf | NIEDRIG | **OFFEN** |
| 24 | Stufe 2b (Live-GET-Adapter) | – | umgesetzt; Mock-Tests und Live-Test (12 Messungen, GET only) bestanden |

## 10. Nächste Schritte

1. ~~Prüfung und Freigabe dieses Entwurfs 1.3.~~ Erledigt (27.11.2026, Freigabe als Planungsgrundlage).
2. ~~Festlegung des Projektstandorts.~~ Erledigt (siehe `docs/DECISIONS.md`).
3. ~~Gesonderte Freigabe für das Anlegen der Fixtures (neue GET-Abrufe der 9 Messungen).~~ Erledigt (Erfassungslauf, offline übernommen; siehe `tests/fixtures/README.md`).
4. ~~Implementierung als eigenes Arbeitspaket.~~ Erledigt für Stufen 1, 2a, 2b, 3a (§12), 3b (§12.1) und 3c (§12.2). Der Live-Test der Stufe 3b ist in `docs/DECISIONS.md` festgehalten.

## 11. Änderungshistorie

| Version | Änderungen |
|---|---|
| 1.0 | Erstfassung |
| 1.1 | B(T) für THD, Quantum-Intervalle, Laufzeitgrenze 2·B |
| 1.2 | B(x) für THD/Hn/Noise; Regressionswerte; Spaltenköpfe; ppo = 3; `REW_THD_DBFS_INCONSISTENT`; P1, P6 |
| 1.3 | `RawResponse`-Provenienz; `INVALID_VALUE`; exakter Frequenzvergleich; Harmonischenprofil mit S∩; `PROFILE_INCOMPLETE`; SPL-Unterdrückung; 1-dB-Schwelle als FESTLEGUNG; Berichtsdarstellung `NOISE_LIMITED`; Aussagegrenze der Tests; vorläufige Regressionswerte; Entscheidungen C1–C4 |
| 1.3 (Freigabe) | Konsolidierte Spezifikation 1.3 (302-Zeilen-Fassung), geprüft und vom Projektleiter freigegeben am 27.11.2026. |
| 1.3 (Zählwerte) | Zählwerte korrigiert: 260 → 270 Zeilen bzw. Noise-Werte; 19 Zeilen ohne Harmonische (`NO_HARMONICS`); 251 Zeilen mit Harmonischen und 1715 Hn-Werte unverändert. Belegt durch die gesicherten Rohbytes des Erfassungslaufs. Noise-Kennzahl 0,992611 an 270 Werten neu geprüft (unverändert). Regressionswerte nicht geändert. Details in DECISIONS.md. |
| 1.3 (Regressionswerte) | Regressionswerte aus den gesicherten Rohbytes nachgerechnet: THD je Fixture; Hn und Noise je Fixture neu in §8.3. Alle Werte reproduziert, keine Wertänderung. §9 Nr. 9 und Nr. 10 geschlossen, Restbeobachtung zu `L+R Feb 2` bleibt OFFEN. |
| 1.3 (Stufe 2a, Entwurf) | §3 `source_kind`, `http_status` und Zeitstempel für Datei-Quellen; §7 Stufe-2a-Festlegungen; §8.4 Testfälle für Datei-Quelle; §9 Nr. 23–24. Festlegungen in `docs/DECISIONS.md`. |
| 1.4 (28.11.2026) | Freigegeben. Ergänzt um Stufe 2b (§7, Fehlercodes `API_UNAVAILABLE`, `API_REDIRECT_REJECTED`) und §9 Nr. 24 (Stufe 2b umgesetzt). Festlegungen in `docs/DECISIONS.md`. |
| 1.5 (Entwurf) | §12 Stufe 3a als Entwurf ergänzt. Nicht freigegeben. |
| 1.5 (Stufe 3a umgesetzt) | §12 als umgesetzt markiert: Bänder, Ausgabeformat und Kommandozeile gemäß `docs/DECISIONS.md`. Umsetzung in `band_stats.py`, `multi.py`, `compare.py`; Tests in `tests/test_compare_multi.py`. Die Version 1.5 ist noch nicht als Freigabe festgesetzt. |
| 1.5 (Stufe 4 umgesetzt, 30.11.2026) | §13 Messketten-Prüfung (Abstandstest, FUNDAMENTAL_DIP_ARTIFACT) nach Review überarbeitet. Nicht freigegeben. |
| 1.5 (`REW_PRE_540`, 04.12.2026) | §14.3 Hinweis für Messungen vor REW 5.40, Messungsebene (§6). Nicht freigegeben. |
| 1.5 (Provenienz `live_check`, 04.12.2026) | §14.2: Abfragezeiten in UTC und `linked_uuids`; §13: R aus der Wiederholmessung statt Ersatzwert. Nicht freigegeben. |
| 1.5 (`REW_VERSION_UNKNOWN`, 04.12.2026) | §6/§14.3: unbekannte oder fehlende Version wird nicht mehr als `REW_PRE_540` gemeldet, sondern als eigener Hinweis `REW_VERSION_UNKNOWN`. Nicht freigegeben. |
| 1.5 (Stufe 3d umgesetzt, 04.12.2026) | §14 Live-Zusatzprüfung (dBr-Gegenprobe, Messketten-Momentaufnahme). Parser: `unit=dBr` mit Zeilen zu 3 bzw. 5–12 Werten. Nicht freigegeben. |

## 12. Stufe 3a: Mehrmessungs-Vergleich (umgesetzt; Festlegungen in `docs/DECISIONS.md`)

**Ziel:** Reproduzierbare Vergleichsberichte für mehrere Messungen aus den vorhandenen Quellen (Dateiloader, GET-Adapter), ohne neue REW-Abfragen.

**Umfang:**
- Vergleich gegen eine Referenzkurve für N Messungen, je Paar mit `compare_curves` konsistent.
- Differenzen von THD und Hn in dB je gemeinsamer Frequenz, nur aus dBFS-Werten (§5). ΔTHD auf S∩ neu berechnet.
- Bandstatistik (Median, Maximum, Frequenz des Maximums) für Bänder 20–100, 100–500 und 500–2000 Hz. Bänder sind FESTLEGUNG (freigegeben 28.11.2026, siehe `docs/DECISIONS.md`).
- Ausgabe als JSON und Markdown; jede Zahl mit Qualitätsstatus und Hinweisen, Berichtskopf nach §6.1.
- Kommandozeile ohne neue Abhängigkeiten.

**Abgrenzung:** keine Kompression, Stepped-Daten, RTA oder IMD (§1); keine Bewertung „gut/schlecht“ und keine Grenzwerte (§1, §9 Nr. 20); keine Schreibzugriffe auf REW; keine SPL-Kennzahlen bei `NO_CALIBRATION` oder `CALIBRATION_UNCONFIRMED`; keine Grafik.

**Abnahme:** Übereinstimmung mit `compare_curves` je Paar; Selbstvergleich ergibt Differenz 0; `GRID_MISMATCH` und `HARMONIC_SET_MISMATCH` wie in §6 (BESTÄTIGT durch `test_report_flags_grid_mismatch` und `test_report_flags_harmonic_set_mismatch`); Ausgabe deterministisch bis auf `fetched_at_utc` (BESTÄTIGT durch `test_cli_writes_deterministic_outputs_without_paths`); Testpfad ohne `POST`, `PUT` oder `DELETE` (BESTÄTIGT durch `test_stage_3a_source_has_no_write_methods_or_http` und `test_cli_makes_no_http_request`) und ohne Schreibzugriff auf `tests/fixtures/` (BESTÄTIGT durch `test_cli_refuses_output_under_fixtures`).

**Festlegungen:** Bänder, Ausgabeformat, Mehrkurven-Logik und Kommandozeile sind in `docs/DECISIONS.md` (Stufe 3a) festgelegt. **Offen:** Modus über UUIDs (GET-Adapter), siehe 12.1.

### 12.1 Stufe 3b: UUID-Modus der Kommandozeile (FREIGEGEBEN durch den Projektleiter, 28.11.2026)

Dieser Abschnitt ist durch den Projektleiter freigegeben. Er gehört zu Version 1.5. **Umgesetzt** in `compare.py` (`main`); Tests mit Mock-Opener in `tests/test_compare_multi.py` (Bänder-Gleichheit mit Dateimodus, nur GET auf 127.0.0.1, MODE_MIXED und MODE_INCOMPLETE ohne Pfade, Abbruch ohne Ausgabe bei API_UNAVAILABLE, ungültiger Port ohne Anfrage). Der Live-Test gegen REW ist nicht durchgeführt und braucht eine gesonderte Freigabe.

- **Eingabe:** `--reference-uuid UUID` für die Referenz, `--uuid UUID` (mehrfach) für weitere Messungen, `--out DIR` wie in 3a. Optional `--port` (Standard 4735, §7 Stufe 2b).
- **Kein Mischen:** Dateiquelle (Verzeichnisse) und UUID-Modus schließen sich aus. Mischen ergibt einen Fehler mit Code, ohne Pfade.
- **Abruf:** Je UUID `fetch_measurement` aus `sources/rew_api.py`. Ausschließlich `GET` auf `127.0.0.1`, Fehlerverhalten wie §7 Stufe 2b.
- **Fehler:** Scheitert ein Abruf, bricht der gesamte Lauf mit Fehlercode ab und schreibt keine Ausgabe. Meldungen enthalten keine URL und keinen Pfad.
- **Ausgabe:** Wie 3a (JSON und Markdown, keine Titel oder Pfade). Die Provenienz `fetched_at_utc` je Abruf bleibt in den Rohantworten der Messung erhalten; der Vergleichsbericht übernimmt sie nicht.
- **Tests:** Nur mit Mock-Opener. Kein Live-Zugriff auf REW. Ein Live-Test braucht eine gesonderte Freigabe des Projektleiters.
- **Referenz-UUID in der Ausgabe:** Vorschlag angenommen. Die Referenz-UUID erscheint im Bericht wie in 3a. Eine UUID ist keine Titel- oder Pfadangabe.
- **Teilfehler:** Vorschlag angenommen. Kein Wiederholen; der Lauf bricht beim ersten Fehler ab (siehe oben).
- **Rückgabecodes:** Eingabefehler (Modus, UUID-Format, Port, fehlende Angaben, Ausgabe unter `fixtures`) ergeben Rückgabe 2 vor jeder Anfrage. Abruf- und Laufzeitfehler ergeben Rückgabe 1.
- **Status:** Die beiden Punkte aus dem Entwurf sind festgelegt; der Abschnitt ist freigegeben (siehe Überschrift).

### 12.2 Stufe 3c: Frequenzen mit PROFILE_INCOMPLETE im Vergleich (FREIGEGEBEN durch den Projektleiter, 28.11.2026)

Freigegeben. Gehört zu Version 1.5. **Umgesetzt** in `multi.py` (`profile_incomplete_freqs`, Markdown-Zeile); Tests in `tests/test_compare_multi.py`. Die Testkonstruktion analysiert die veränderte Kurve neu, damit das Profil zur Harmonikmenge passt.

**Begründung:** `PROFILE_INCOMPLETE` erscheint im Vergleich als reines Flag. Die betroffenen Frequenzen müssen in der JSON gesucht werden (Befund im Live-Test, DECISIONS.md). Die Ausgabe der Frequenzen beseitigt diesen Aufwand, ohne Werte oder Regeln zu ändern.

**Umfang (minimal):**
- Je Vergleich in `vergleich.json` ein Feld `profile_incomplete_freqs_hz`: die Frequenzen der gemeinsamen Punkte mit S∩ = {2}, aufsteigend, ohne Duplikate.
- In `vergleich.md` je Vergleich eine Zeile mit diesen Frequenzen, oder "keine", wenn die Liste leer ist.
- Keine Änderung an Flags, Bändern, Schwellen oder Rechenregeln.

**Abgrenzung:** Keine Ursachenanalyse bei REW; keine Bewertung der Punkte; keine neuen Flags; kein Live-Zugriff.

**Abnahme:** Liste leer bei identischen Messungen; Liste stimmt mit den Punkten aus `PROFILE_INCOMPLETE` überein (Testkonstruktion wie bei den Mismatch-Tests, ein Punkt ohne H3); deterministische Ausgabe; keine Titel oder Pfade.

**Alternativen (nicht empfohlen):** (a) Nichts ändern, Befund bleibt in DECISIONS.md. (b) Zusätzlich die Frequenzen von `NOISE_LIMITED` ausgeben. Das ist ein größerer Umfang ohne belegten Bedarf.

**Festlegung (Projektleiter):** In der Markdown-Ausgabe nur eine Zeile je Vergleich, nicht pro Band.

## 13. Stufe 4: Messketten-Prüfung (Auftrag des Projektleiters „1+2 frei“, 30.11.2026; Umfang siehe unten)

**Status:** umgesetzt in `chain_check.py`; unabhängiges Review 30.11.2026: CHANGES_REQUIRED, alle Befunde eingearbeitet. Gehört zu Version 1.5 (nicht freigegeben, siehe DECISIONS.md).

**Ziel:** Bei der Messung zu Hause prüfen, ob der gemessene Klirr vor dem akustischen Übertragungsweg entsteht (DAC, DSP, Verstärker, Chassis; Urteil `SPEAKER`) oder danach im Mikrofon (UMIK-1 einschließlich seines Wandlers), und Punkte kennzeichnen, deren relativer Klirr durch den Übertragungsweg verfälscht ist. Lautsprecher- und Elektronikverzerrung trennt Stufe 4 nicht (ABGELEITET aus den Vorhersagen unten; präzisiert 09.12.2026, DECISIONS.md).

**Messablauf (FESTLEGUNG):**
- Ein Lautsprecher, Mikrofon auf Achse.
- Zwei Sweeps mit **gleicher Ansteuerung**: einmal bei 1 m (fern), einmal bei 0,5 m (nah). Nicht näher als 0,5 m.
- Höchstens 85 dB SPL am Mikrofon.
- Ausführliche Anleitung: Spatial-Analyzer `docs/ZUSATZMESSUNGEN_ZUHAUSE.md`, Teil C. Das ist nur ein Verweis, keine gemeinsame Struktur.

**Umfang (FESTLEGUNG):**
- Nur Sweep-Distortion-Daten wie in Stufe 1 (§2, ppo = 3), keine neuen Endpunkte.
- IMD-, RTA- und Limiter-Auswertung bleiben ausgeschlossen (§1). Diese Tests werden weiter von Hand ausgewertet.

**Modul:** `chain_check.py`; Kommandozeile `python -m rew_distortion.chain_check --near DIR --far DIR --out DIR` oder `--near-uuid/--far-uuid` (nur GET).
- Fehlerverhalten wie §12.1. Dieselbe Messung als nah und fern ergibt `SAME_MEASUREMENT` mit Rückgabe 2.
- Ausgabe `messkette.json` und `messkette.md` ohne Titel und Pfade. Die Anzahl gemeinsamer Frequenzen wird mit ausgegeben.

**Prüfung 1, FUNDAMENTAL_DIP_ARTIFACT (Hinweis):**
- Equivalent-Input-Bezug: `EID_n(f) = Hn_dbfs(f) − fund_dbfs(n·f)`. Das Flag wird gesetzt, wenn |fund_dbfs(n·f) − fund_dbfs(f)| ≥ 6 dB. Die Schwelle ist eine FESTLEGUNG (Arbeitswert, OFFEN).
- Das Flag markiert **jede** Übertragungsdifferenz zwischen f und n·f, nicht nur einen Raum-Dip, sondern auch Spitzen und Filterflanken. Es ist nur ein Hinweis und ändert keinen Wert (§6).
- Gültigkeit des EID-Bezugs (ABGELEITET, mit Einschränkungen):
  - `fund(n·f)` enthält die gesamte Kette vor der Nichtlinearität, also auch DSP-EQ, aktive Weiche und Verstärkerfrequenzgang. Der Klirr des Chassis entsteht erst danach und sieht diese Kette bei n·f nicht. Bei aktiven Systemen ist der EID-Wert deshalb um deren Frequenzgang verfälscht (Beispiel: Sub-Tiefpass 24 dB/Okt. → bis zu 24 dB).
  - Ob REW über der Frequenz einen konstanten Stimuluspegel ausgibt, ist **OFFEN**.
  - Ob REW die Harmonischen anders fenstert als die Grundwelle, ist **OFFEN**.
  - Die Interpolation von `fund(n·f)` erfolgt linear in log(f) (ABGELEITET; REW-Raster §9 Nr. 18 OFFEN).
  - Bei ppo = 3 sind schmale Dips nicht sichtbar.

**Prüfung 2, Abstandstest:** Nur exakt gleiche Frequenzen, H2 und H3.

Größen:
- ΔH(x) = fund_near(x) − fund_far(x)
- ΔHn_rel = Änderung von (Hn − fund) zwischen nah und fern

Vorhersagen (ABGELEITET, schwache polynomiale Nichtlinearität, vom Review bestätigt):
- **Lautsprecher:** ΔHn_rel = ΔH(n·f) − ΔH(f). Darunter fällt alles, dessen Klirr über den Übertragungsweg läuft: Chassis, Verstärker, DAC.
- **Mikrofon:** ΔHn_rel = (n − 1)·ΔH(f). Der Frequenzgang der Kapsel bei n·f ist in beiden Messungen gleich und fällt heraus. Kurz vor dem Clipping steigt die Steigung über n − 1.
- Klirr, der über einen anderen Pfad entsteht (z. B. ein Gegenstand, der im Raum rasselt), passt zu keiner der beiden Hypothesen und landet in INCONCLUSIVE.

Urteil je Punkt (R = Wiederholbarkeit, Standard 1 dB, FESTLEGUNG), in dieser Reihenfolge:

> **R aus der Wiederholung (FESTLEGUNG, 04.12.2026):** Der Standard 1 dB ist nur ein Ersatzwert. Für den echten Abstandstest wird R aus der Wiederholmessung bestimmt (`MK_1m_A` gegen `MK_1m_B`, gleicher Aufbau): größter Wert „ΔHn Max (dB)“ aus `python -m rew_distortion.compare` in den Bändern zwischen 300 Hz und 2 kHz, übergeben als `--repeatability-db`. Ob R und die Dip-Schwelle 6 dB taugen, ist **OFFEN** und wird erst an echten Wiederhol- und Abstandsmessungen beurteilt (ab April 2027).

1. NO_HARMONIC: Hn fehlt in einer der Messungen (z. B. gekürzte Randzeile)
2. OUTSIDE_RANGE: n·f liegt außerhalb des Bands (`--band`, dann womöglich ein anderer Treiber) oder außerhalb des Rasters
3. NOISE_LIMITED: der Punkt trägt NOISE_LIMITED, oder Hn ≤ Noise
4. NOT_DISTINGUISHABLE: |Vorhersage Lautsprecher − Vorhersage Mikrofon| ≤ 2R
5. SPEAKER: |ΔHn_rel − Vorhersage Lautsprecher| ≤ R
6. MIC_DISTORTION_DOMINANT: |ΔHn_rel − Vorhersage Mikrofon| ≤ R
7. sonst INCONCLUSIVE

Jeder Punkt wird als `interpolated` markiert, wenn n·f nicht exakt auf dem Raster liegt. Bei ppo = 3 betrifft das jedes H3 und auf dem ISO-Nennraster auch einzelne H2 (z. B. 2·63 = 126 Hz, Rasterpunkt 125 Hz). Unsortierte Frequenzen ergeben in der Kommandozeile `INVALID_VALUE` mit Rückgabe 1.

**Gesamturteil (FESTLEGUNG):**
- Gewertet werden nur **nicht interpolierte** Punkte mit SPEAKER, MIC oder INCONCLUSIVE.
- **MIC_DISTORTION_DOMINANT** ab 3 Punkten und mindestens 20 % der gewerteten Punkte.
- **SPEAKER** ab 3 Punkten und mindestens 80 % der gewerteten Punkte.
- Sonst **INCONCLUSIVE**.
- Begründung: Mit einem einzelnen Punkt läge die Fehlurteilsquote bei rund 35 % (Review-Abschätzung). Interpolierte Punkte könnten ein falsches MIC-Urteil erzeugen.

**Gültigkeit (FESTLEGUNG):**
- Nur in einem Frequenzbereich, in dem ein Treiber Grundwelle und Harmonische abstrahlt. Die Option `--band` prüft das für f **und** n·f.
- Ob die Mikrofonkalibrierung die relativen Größen beeinflusst, ist OFFEN (§9 Nr. 14).
- Keine Aussage über die absolute Messgenauigkeit (§1, §9 Nr. 20).

**Tests:**
- `tests/test_chain_check.py`: Modellkurven sowie CLI (deterministisch, ohne Netz im Dateimodus, Eingabefehler vor jeder Anfrage, keine Ausgabe unter `fixtures`).
- `tests/test_chain_check_timedomain.py`: **unabhängig** vom Code.
  - Sinus → Polynom → IIR-Filter (Lautsprecherfall) bzw. Sinus → Filter → Polynom (Mikrofonfall) im Zeitbereich, Pegel per DFT. Erwartet wird SPEAKER bzw. MIC.
  - Von Hand nachgerechnete Literalfälle.
  - NO_HARMONIC, Bandgrenze bei n·f.
  - Interpolierte H3 und ein einzelner MIC-Punkt entscheiden das Gesamturteil nicht.

Ein Live-Test gegen REW braucht eine gesonderte Freigabe.

## 14. Stufe 3d: Live-Zusatzprüfung (Auftrag des Projektleiters, 04.12.2026; Version 1.5, nicht freigegeben)

Modul `live_check.py`, Kommandozeile `python -m rew_distortion.live_check`. Nur `GET` auf 127.0.0.1, gleicher Opener, Timeout und Größengrenze wie Stufe 2b. Der Ablauf von Stufe 1 bis 4 bleibt unverändert. Die fünf Rollen und `SourceInfo` werden nicht erweitert.

**14.1 dBr-Gegenprobe.** Abfrage `GET /measurements/{uuid}/distortion?unit=dBr&ppo=3`.
- Kopfzeile: `Freq (Hz)`, `Fundamental (dB)`, `THD (dBr)`, `Noise (dBr)`, `H2 (dBr)` … `H9 (dBr)` (BESTÄTIGT, live 04.12.2026).
- Zeilen ohne Harmonische haben nur 3 Werte `[freq, fund, noise]`, weil REW dann keine THD in dB liefert (BESTÄTIGT, live). Eine Zeile mit 4 Werten ist bei dBr `INVALID_DATA_LAYOUT`.
- Der Vergleich nutzt die eigenen relativen Werte aus der dBFS-Abfrage: THD `10·log10(Σ 10^(Hn/10)) − Fundamental`, jede Harmonische `Hn − Fundamental`, Noise `Noise − Fundamental`. Frequenzen, Zeilenzahl und Harmonischenzahl müssen exakt passen, sonst `UNIT_MISMATCH`.
- Flags je Punkt: `REW_THD_DBR_INCONSISTENT`, `REW_HARMONIC_DBR_INCONSISTENT`, `REW_NOISE_DBR_INCONSISTENT` (nur Hinweis). Toleranz 0,05 dB = **FESTLEGUNG** (Arbeitswert). Beobachtet wurde höchstens 0,001 dB, auch bei Messungen mit falscher dBFS-THD-Spalte (§9 Nr. 1).

**14.2 Messketten-Momentaufnahme** (`--settings`). Abfragen: `/audio/input-distortion-compensation-polynomial`, `/audio/output-distortion-compensation-polynomial`, `/generator/full-scale-vrms`, `/audio/input-cal`.
- Fail-closed (`INVALID_DATA_LAYOUT`): leeres `compensations`, Schlüssel außer 1–6 Ziffern, leere oder ungleich lange Koeffizienten/Phasen, Full Scale ≤ 0 oder nicht in `V`.
- Whitelist: Polynom-Koeffizienten und -Phasen je Schlüssel mit `neutral`, Full-Scale-Spannung (nur Einheit `V`), `dBFSAt94dBSPL`, `fullScaleSineVrms`, C-Bewertung und getrennte Kalibrierung je Eingang (nur echte Wahrheitswerte, sonst leer) sowie `cal_file_set` (nur ja/nein). Ist die Kalibrierung je Eingang getrennt oder unbekannt, werden die Kalibrierwerte nicht ausgewertet (`cal_not_evaluated`). Kalibrierpfade und Gerätenamen werden nie ausgegeben.
- Flags: `SETTINGS_AT_QUERY_TIME` immer, denn das sind die aktuellen REW-Einstellungen, keine Eigenschaften einer Messung. `POLYNOMIAL_ACTIVE`, wenn ein Polynom nicht neutral ist (neutral: erster Koeffizient 1, weitere 0, alle Phasen 0).
- Für eine Messung gelten die Werte nur, wenn sie unmittelbar bei der Messung abgefragt wurden (**FESTLEGUNG**). Ob REW diese Werte je Messung speichert, ist **OFFEN**.
- Provenienz (seit 04.12.2026): Der Bericht trägt `query_started_utc` und `query_finished_utc` (UTC, ISO 8601), die Momentaufnahme `linked_uuids` (die mit `--uuid` im selben Lauf abgefragten Messungen; leer ohne `--uuid`). Das belegt **Abfragezeit und gemeinsamen Lauf**, nicht den Messzeitpunkt und nicht, dass die Einstellungen beim Sweep galten (ABGELEITET nur, wenn der Lauf direkt nach dem Sweep ohne Einstellungsänderung erfolgte).

**14.3 Messungen vor REW 5.40** (`REW_PRE_540`, Messungsebene, nur Hinweis).
- Grundlage sind die Release Notes von REW 5.40 (Issue #2): Die Sweep-Verzerrung nutzt seither frequenzabhängige Fenster für den Rauschboden. Klirr- und Noise-Werte vor und nach 5.40 sind deshalb vor allem im Hochton nicht direkt vergleichbar (ABGELEITET aus den Release Notes, nicht selbst gemessen).
- Regel: `REW_PRE_540` wird gesetzt, wenn `rew_version` dem Muster `V?Major.Minor[.Patch][ beta|Beta N]` entspricht und kleiner als 5.40 ist. Fehlt `rew_version` oder passt die Schreibweise nicht, wird stattdessen `REW_VERSION_UNKNOWN` gesetzt: „Version unbekannt“ ist nicht dasselbe wie „älter als 5.40“, 5.40 gilt aber auch dann als nicht belegt (FESTLEGUNG, fail-closed; getrennt seit 04.12.2026 nach externer Prüfung). Belegte Schreibweisen: `V5.20.13`, `V5.40 beta 115`.
- Er sperrt keine Ausgabe. Die eigene THD aus den dBFS-Harmonischen bleibt gültig. Der Vergleich verschiedener Versionen meldet weiterhin `VERSION_MIX`.
- Nicht betroffen: Die 5.40-Korrekturen zu Stepped-Sine-THD (Begrenzung auf H9), ENOB und Stepped-IMD betreffen Daten, die dieses Werkzeug nicht auswertet (§1: nur Sine Sweep). Dafür gibt es keinen Hinweis.
