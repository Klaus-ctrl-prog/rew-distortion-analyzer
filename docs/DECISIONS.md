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

## Korrektur der Zählwerte (Erfassungslauf capture_20261127T112555906373Z)

| Datum | Thema | Festlegung |
|---|---|---|
| 27.11.2026 | Zählwerte | Der Erfassungslauf stoppte bei der Plausibilitätsprüfung: 270 statt 260 Zeilen, 270 statt 260 Noise-Werte. Ursache: Der Sollwert 260 war nicht belegt, er stammte aus einer fehlerhaften Ableitung. Die gesicherten Rohbytes zeigen je Messung 30 Zeilen (in dBFS und Prozent identisch), insgesamt 270, davon 19 ohne Harmonische (`NO_HARMONICS`) und 251 mit Harmonischen. Die Summen 251 und 1715 stimmen. Neue Sollwerte: 270 / 251 / 1715 / 270, übernommen in §2/§8 der Spezifikation und `EXPECTED_COUNTS`. |
| 27.11.2026 | Nicht geändert | Regressionswerte (§8.2/§8.3), Toleranzen und Noise-Kennzahl 0,992611 (an 270 Werten neu geprüft, unverändert). |

**Offen (nicht geklärt):** Die Messung L+R Feb 2 (UUID `d098ae5a-…`) hat im Erfassungslauf 30 Zeilen ab 20 Hz. Frühere Auswertungen in der Sitzung zeigten für dieselbe UUID 33 Zeilen ab 10 Hz. Ob REW das Raster geändert hat oder die früheren Auswertungen fehlerhaft waren, ist ohne die damaligen Rohdaten nicht festzustellen. Die Regressionswerte, die auf den früheren L+R-Daten beruhen (§8.3: 0,888428), gelten daher als nicht reproduziert.

## Reproduktion der Regressionswerte und Übernahme der Fixtures

| Datum | Thema | Festlegung |
|---|---|---|
| 27.11.2026 | Titel für Git | Die Messungstitel (z. B. `L+R Feb 2`, `04.02.23 10:01`) sind ausdrücklich als unkritisch für Git freigegeben. |
| 27.11.2026 | Regressionswerte | Aus den gesicherten Rohbytes nachgerechnet. Alle Werte stimmen mit §8.3 bis auf sechs Nachkommastellen überein: THD je Fixture (u. a. `L+R Feb 2` 0,888428), Hn global 0,994840, Noise global 0,992611. Neu aufgenommen: Hn und Noise je Fixture (§8.3). Keine Wertänderung. |
| 27.11.2026 | §9 | Nr. 9 (Hn/Noise je Fixture) geschlossen. Nr. 10 (Zählwerte und Regressionswerte) geschlossen. |

**Offen (Restbeobachtung):** Im Erfassungslauf hat `L+R Feb 2` (UUID `d098ae5a-…`) 30 Zeilen ab 20 Hz. Eine frühere Auswertung in der Sitzung nannte 33 Zeilen ab 10 Hz. Die Regressionswerte sind davon nicht betroffen, weil sie nur Zeilen mit Harmonischen verwenden und sich reproduzieren lassen. Die Ursache des früheren Befunds ist ohne die damaligen Rohdaten nicht festzustellen.

**Übernahme ins Repository:** Die 19 Git-Kandidaten (Bodies und Metadaten) sowie das Manifest des Laufs und die Prüfbescheinigung wurden datenschutzgeprüft und unter `tests/fixtures/capture_20261127T112555906373Z/` abgelegt. Die zehn lokalen Originalantworten bleiben außerhalb des Repositorys.

## Stufe 2a: Lokaler Datei-Loader (Festlegungen der Implementierung)

Die Spezifikation ist für diese Punkte noch nicht angepasst (§3, §7, §8, §11 offen, siehe Vorschlag).

| Datum | Thema | Festlegung |
|---|---|---|
| 28.11.2026 | Endpunkte | `/version` und `/measurements` sind fest. Der Endpunkt `/measurements/{uuid}` und die beiden Distortion-Pfade (`unit=dBFS` bzw. `unit=percent`, `ppo=3`) werden aus der UUID gebildet. Das Manifest enthält keine Pfade. |
| 28.11.2026 | Manifest | Keine Schema-Version. Genau die Schlüssel `uuid` und `responses`, je Rolle genau `file`. Größenlimit 1 MiB. |
| 28.11.2026 | Mehrfachverweise | Mehrere Rollen dürfen auf dieselbe Datei verweisen. Jede Rolle wird einzeln gelesen und gezählt. |
| 28.11.2026 | Größen | Je Antwortdatei 5 MiB, gesamt 25 MiB inklusive Manifest. |
| 28.11.2026 | Links und Junctions | Symlinks und Junctions am Messungsverzeichnis, als Dateieintrag oder als `manifest.json` ergeben `FILE_NOT_REGULAR`. Die Prüfung läuft vor jeder Pfadauflösung. |
| 28.11.2026 | Dateinamen | Abgewiesen mit `FILE_PATH_REJECTED`: `..`, absolute Pfade, Trennzeichen, `:`, NUL, Steuerzeichen, Surrogate, `<>"\|*?`, Endung auf Leerzeichen oder Punkt, Gerätenamen einschließlich `CONIN$` und `CONOUT$`. Alle Namen werden vor dem ersten Dateizugriff geprüft. |
| 28.11.2026 | Fehlerpriorität | Manifest, dann Namen, dann Antwortdateien, dann Parser, dann `UUID_MISMATCH`. |
| 28.11.2026 | PPO | Der Wert muss eine kanonische Ganzzahl ohne führende Nullen sein. Der Parametername wird case-insensitiv und URL-dekodiert verglichen. Genau ein Parameter je Distortion-Pfad. Der Wert muss dem `ppo` der Quelle entsprechen. Sonst `INVALID_VALUE`. |
| 28.11.2026 | `fetched_at_utc` | Bei `file` der Zeitpunkt des Einlesens, bei `rew_api` der Zeitpunkt des Empfangs. |
| 28.11.2026 | `source_kind` | `rew_api` oder `file`. Bei `file` ist `http_status` leer. |

**Offen:** Die Spezifikation muss die Festlegungen aufnehmen (siehe Vorschlag). `public_view` und `request_path` sind nicht festgelegt. Stufe 2b ist zurückgestellt.

## Stufe 2b: Live-GET-Adapter (Festlegungen, Freigabe durch den Projektleiter)

| Datum | Thema | Festlegung |
|---|---|---|
| 28.11.2026 | Transport | Nur `GET`, Host fest `127.0.0.1`, Port Standard 4735 (als Parameter), Timeout 10 s. Weiterleitungen werden abgelehnt, Proxys sind abgeschaltet. |
| 28.11.2026 | Fehlercodes | `API_UNAVAILABLE` für Verbindungsfehler und Timeout, ohne URL in der Meldung. `API_REDIRECT_REJECTED` für Weiterleitungen. |
| 28.11.2026 | Größe | 5 MiB je Antwort. Überschreitung ergibt `FILE_TOO_LARGE`. |
| 28.11.2026 | Ablauf | Pro Antwort `check_http_status` vor dem Parsen, danach `assemble_measurement` wie bei der Dateiquelle. |
| 28.11.2026 | Weiterleitung ohne Location | Eine 3xx-Antwort ohne Location ergibt ebenfalls `API_REDIRECT_REJECTED`, nicht `HTTP_UNEXPECTED`. |
| 28.11.2026 | Verbindungsabbruch im Körper | `http.client.HTTPException` (z. B. `IncompleteRead`) ergibt `API_UNAVAILABLE`. |
| 28.11.2026 | Port | Ganzzahl von 1 bis 65535, kein `bool`. Sonst `InvalidValueError`, vor jeder Anfrage. |

**Live-Test (28.11.2026, Freigabe durch den Projektleiter):** REW antwortete auf `GET /version` mit 200. Die Messungsliste enthielt 12 Messungen. Alle 12 Abrufe über `fetch_measurement` waren erfolgreich (je 31 Punkte, `ppo` 3). Es wurde nur `GET` auf `127.0.0.1` gesendet. Es wurden keine Dateien angelegt und keine Titel oder Pfade ausgegeben.

## Stufe 3a: Festlegungen (Freigabe durch den Projektleiter)

| Datum | Thema | Festlegung |
|---|---|---|
| 28.11.2026 | Bänder | Feste Frequenzbänder für die Bandstatistik (Median, Maximum, Frequenz des Maximums): 20–100 Hz, 100–500 Hz, 500–2000 Hz. Die Statistik ist als Festlegung gekennzeichnet und keine Aussage über physikalische Genauigkeit. |
| 28.11.2026 | Ausgabeformat | Ausgabe als JSON (maschinenlesbar) und Markdown (lesbar). HTML und Grafiken sind zurückgestellt. |
| 28.11.2026 | Mehrkurven-Logik | N Kurven werden gegen eine Referenzkurve verglichen (N−1 Paarvergleiche mit der bestehenden `compare_curves`). Keine N×N-Matrix. `compare.py` und `report.py` bleiben in der Paarlogik unverändert; neu ist nur eine dünne Schleife mit einer Liste von Berichten. |
| 28.11.2026 | Bedienung | Kommandozeile als Modul mit `argparse`, aufrufbar über `python -m rew_distortion.compare`. Eingabe zunächst Messungsverzeichnisse (Dateiquelle). Modus über UUIDs (GET-Adapter) später. Ausgabe als JSON und Markdown in ein angegebenes Verzeichnis außerhalb von `tests/fixtures/`. Keine neue Abhängigkeit. |

**Stand:** Stufe 3a ist umgesetzt (siehe [SPECIFICATION.md §12](SPECIFICATION.md#12-stufe-3a-mehrmessungs-vergleich-umgesetzt-festlegungen-in-docsdecisionsmd)). Stufe 3b (UUID-Modus, §12.1) ist freigegeben und umgesetzt.

**Live-Test Stufe 3b (28.11.2026, Freigabe durch den Projektleiter):** UUID-Modus gegen die lokale REW-API, ausschließlich GET auf 127.0.0.1. Drei Messungen (eine Referenz, zwei Vergleiche), Rückgabe 0. Je Vergleich 31 gemeinsame Frequenzen, in allen drei Bändern belegt. Die Messungsliste enthielt 8 Einträge; Titel und Pfade wurden nicht ausgegeben und nicht gespeichert. Beide Vergleichsberichte tragen `PROFILE_INCOMPLETE` (Definition §6: S bzw. S∩ = {2}). Im Live-Lauf betrifft das 2 von 31 Punkten, beide zugleich `NOISE_LIMITED`; dieselbe Erscheinung zeigen die gespeicherten Fixture-Zeilen. Der Code arbeitet korrekt. Ursache (ABGELEITET): REW liefert an rauschbegrenzten Rändern gekürzte Zeilen. Warum REW kürzt, ist nicht belegt (OFFEN); ob Live- und Fixture-Messungen identisch sind, ist nicht abgeglichen.

## Stufe 4: Messketten-Prüfung (Auftrag des Projektleiters, 30.11.2026)

| Datum | Thema | Festlegung |
|---|---|---|
| 30.11.2026 | Umfang | Nur Sweep-Distortion-Daten (Abstandstest, FUNDAMENTAL_DIP_ARTIFACT). IMD- und Limiter-Test bleiben außerhalb (§1); Auswertung von Hand nach Spatial-Analyzer `docs/ZUSATZMESSUNGEN_ZUHAUSE.md`. |
| 30.11.2026 | Schwellen | R = 1 dB (ersetzbar durch die gemessene Wiederholbarkeit), Dip-Schwelle 6 dB, Harmonische H2/H3. Arbeitswerte, OFFEN. |
| 30.11.2026 | Gesamturteil | Nach Review: nur nicht interpolierte Punkte; MIC ab 3 Punkten und ≥ 20 %, SPEAKER ab 3 Punkten und ≥ 80 %, sonst INCONCLUSIVE. |
| 30.11.2026 | Review | Unabhängiges Review (Sonnet): CHANGES_REQUIRED, 10 Befunde (Band auch für n·f, Interpolation bei H3, Einzelpunkt-Urteil, EID-Einschränkungen, NO_HARMONIC, Monotonie, leere/gleiche Kurven, Band-Grenzen, tautologische Tests, Kennzeichnung). Alle eingearbeitet; unabhängiger Zeitbereichstest ergänzt. |

## Wartung (Projektleiter Opus, 04.12.2026)

| Datum | Thema | Festlegung |
|---|---|---|
| 04.12.2026 | Rolle | Der Nutzer hat Opus zum Projektleiter bestimmt; Opus erteilt die nach `CLAUDE.md` nötigen Aufträge für Wartung, Commits und Merges. REW-Zugriffe und -Einstellungen sowie Sichtbarkeit bleiben beim Nutzer. |
| 04.12.2026 | Lint | PR #5: acht ungenutzte Test-Importe entfernt, `ruff.toml` (E/F/W, E501 aus). Details: [WARTUNG_20261204.md](WARTUNG_20261204.md). |
| 04.12.2026 | Paket | `pyproject.toml` (setuptools, `src`-Layout, keine Laufzeit-Abhängigkeiten); CI installiert mit `pip install -e .`, prüft Ruff und den Start von `chain_check` außerhalb von `src/`. `tests/conftest.py` bleibt, damit Tests auch ohne Installation laufen. |
| 04.12.2026 | Tests | `chain_check.main()`: UUID-Modus über Mock-Opener (gleiches Ergebnis wie Dateimodus, nur GET auf 127.0.0.1), Abruffehler, gleiche UUID, Portbereich, unvollständiger UUID-Modus, gleiche Messung nach dem Laden, Speicherfehler (Ausgabe ist Datei, Zieldatei ist Verzeichnis), `INVALID_VALUE`; Fehlermeldungen ohne Pfade. Zeilenabdeckung `chain_check.py` 96 %. |
| 04.12.2026 | Live-Test | Freigabe durch den Nutzer („REW ist auf“, Datei in REW geöffnet). REW 5.40 Beta 154, API 0.9.9, nur GET auf 127.0.0.1, Start außerhalb von `src/` über `PYTHONPATH`, Ausgabe außerhalb des Repositorys. `compare` (1 Referenz, 2 Vergleiche): Rückgabe 0, je 31 gemeinsame Frequenzen, 3 Bänder. `chain_check` mit zwei beliebigen Messungen derselben Datei (kein echtes Nah/Fern-Paar, nur Technik): Rückgabe 0, 31 gemeinsame Frequenzen, Gesamturteil INCONCLUSIVE (fachlich ohne Aussage). Gleiche UUID in Großbuchstaben: `UUID_FORMAT` (Rückgabe 2) vor jeder Anfrage. Berichte ohne Pfade und ohne Host. BESTÄTIGT: UUID-Modus von Stufe 3b und 4 läuft gegen echtes REW. OFFEN: fachlicher Test von Stufe 4 mit echter Nah/Fern-Messung (Heimmessung). Ein Test aus PR #6 prüfte Groß-/Kleinschreibung nur scheinbar (UUID ohne Buchstaben); ersetzt durch einen Test auf `UUID_FORMAT`. |

## Pegelprotokoll für die Heimmessung (Projektleiter Opus, 09.12.2026)

Auftrag und Festlegung des Projektleiters. Nur Dokumentation, kein Code. Gilt ab der Heimmessung (ab April 2027).

| Datum | Thema | Festlegung |
|---|---|---|
| 09.12.2026 | Pegelgröße | Maßgeblich ist der **tatsächliche SPL am Mikrofon**, je Messung und Frequenz dokumentiert (Fundamentalpegel), nicht Generatorpegel oder Lautstärkestellung. FESTLEGUNG. |
| 09.12.2026 | Pegelserie | Ein Lautsprecher, Mikrofon auf Achse in 1 m. Pflicht: **75 und 85 dB SPL**. Optional als letzter Schritt **95 dB SPL**, nur nach unauffälligem 85-dB-Lauf und mit wenigen kurzen Sweeps. Begründung: Verzerrung ist pegelabhängig; 95 dB in 1 m liegen etwa im Bereich von Musikspitzen am Hörplatz (ABGELEITET, abhängig von Raum und Hörabstand). FESTLEGUNG. |
| 09.12.2026 | Abbruch | Abbruch der 95-dB-Stufe, wenn der Fundamentalpegel bei +10 dB Ansteuerung um mehr als 1 dB weniger als 10 dB steigt (Kompression oder Limiter) oder Störgeräusche auftreten. Werte oberhalb einer erkannten Kompression gelten nicht als Verzerrungswerte des linearen Betriebs. Schwelle 1 dB: Arbeitswert, OFFEN. |
| 09.12.2026 | Rauschabstand | Mehr Rauschabstand über Sweep-Wiederholungen bzw. längere Sweeps statt über Pegel. Erwarteter Gewinn ca. 10·log10(N) dB bei N Wiederholungen (ABGELEITET); ob REW Harmonische aus gemittelten Sweeps unverfälscht bestimmt, ist OFFEN und wird an der ersten Messung geprüft (Vergleich N = 1 gegen N = 8 bei gleichem Pegel). |
| 09.12.2026 | Gültigkeit | `NOISE_LIMITED`- und `HARMONIC_BELOW_NOISE`-Punkte gelten nicht als belastbare Verzerrungswerte (§6 unverändert). Ergebnisse beschreiben die **gesamte Wiedergabe- und Messkette**; Stufe 4 trennt nur nach dem Ort der Nichtlinearität relativ zum akustischen Übertragungsweg: davor (DAC, DSP, Verstärker, Chassis; Urteil `SPEAKER`) gegen danach (Mikrofon einschließlich seines Wandlers; Urteil `MIC_DISTORTION_DOMINANT`). `SPEAKER` heißt daher „vor dem Übertragungsweg“, nicht „Chassis allein“; Lautsprecher- und Elektronikverzerrung trennt Stufe 4 nicht (bei Aktivlautsprechern ohne Zugang zum Verstärkerausgang mit keiner Messung). Die Trennung gilt nur im Rahmen der Vorhersagen (schwache polynomiale Nichtlinearität, ABGELEITET), nicht für `NOT_DISTINGUISHABLE`- und `INCONCLUSIVE`-Punkte und ist fachlich noch nicht an einem echten Nah/Fern-Paar geprüft (OFFEN). Präzisiert am 09.12.2026 (Auftrag des Projektleiters). |
| 09.12.2026 | Abstandstest | Stufe 4 (§13) bleibt unverändert: höchstens 85 dB SPL am Mikrofon, auch in 0,5 m. Bei gleicher Ansteuerung liegt die nahe Messung etwa 6 dB über der fernen; die ferne Messung daher bei höchstens ca. 79 dB SPL. Die 95-dB-Stufe gilt **nur** für die Pegelserie in 1 m. |
| 09.12.2026 | REW-Schutz (Nachtrag) | Die REW-Abbruchschwelle steht für alle Messungen auf 90 dB SPL und würde die 95-dB-Stufe abbrechen. Nur für die 95-dB-Stufe Generator-Schutz und Messabbruch auf 100 dB SPL, Clipping-Abbruch bleibt an; direkt danach zurück auf 90 dB, im Notes-Feld festgehalten. FESTLEGUNG. |
| 09.12.2026 | Repetitions (Nachtrag) | REW sperrt Repetitions mit akustischer Timing-Referenz und rät bei USB-Mikrofon davon ab (getrennte Takte). Die Pegelserie läuft daher ohne Timing-Referenz (eine Quelle). Der Vergleich N = 1 gegen N = 8 entfällt, wenn REW Repetitions auch dann nicht zulässt; mehr Rauschabstand dann nur über die Sweep-Länge (ca. +3 dB je Verdopplung, ABGELEITET). OFFEN bis zur ersten Messung. |
| 09.12.2026 | Elektrische Referenz | Mit der derzeitigen Kette (USB-Messmikrofon, Wiedergabe über USB) ist kein elektrischer Loopback möglich (Issue #2). Ein späterer Interface-Loopback würde nur die Interface-Strecke erfassen, nicht DAC und Verstärker des Lautsprechers. OFFEN, keine Hardware vorausgesetzt. |

## Noch nicht freigegeben

Stand nach Stufe 4 (01.12.2026; Festlegungen aus den Dokumenten, keine neuen Freigaben):

- Weitere Stufen über Stufe 4 hinaus (nicht spezifiziert), insbesondere das QC-Gate „Messkette dominiert“ (erst nach der Heimmessung).
- Fachlicher Live-Test von Stufe 4 mit echter Nah/Fern-Messung (technischer UUID-Lauf gegen REW am 04.12.2026 erfolgreich).
- Arbeitswerte von Stufe 4 (z. B. 6-dB-Schwelle für `FUNDAMENTAL_DIP_ARTIFACT`) bleiben OFFEN bis zur Messung.
- Offene Punkte aus [SPECIFICATION.md §9](SPECIFICATION.md#9-risiken-und-offene-punkte), insbesondere Nr. 20 (absolute Messgenauigkeit) und Nr. 23.
- Freigabe der Version 1.5 durch den Projektleiter.

## Offline-Auswertung §9 Nr. 1 (REW-THD-dBFS): geprüfte Hypothesen

Ohne neue Messungen, nur die gespeicherten Fixtures (Stand 28.11.2026). Kein Befund zur Ursache bei REW; die Ursache bleibt **OFFEN** (§9 Nr. 1).

- **BESTÄTIGT:** In den Messungen 01 und 02 stimmt die REW-dBFS-THD mit der Formel aus §6 (Summe der Harmonischen in dBFS) auf höchstens 0,18 dB überein.
- **BESTÄTIGT:** In den Messungen 03 bis 09 weicht die REW-dBFS-THD um 30 bis 100 dB ab. Die Abweichung ist nicht konstant und ändert sich zeilenweise.
- **Ausgeschlossen:** Summe nur über die ersten Harmonischen H2 bis Hk; Zugabe des Rauschens; Bezug auf die Fundamentale; fester Versatz pro Messung. In den Messungen 03 bis 09 stimmt keine dieser Größen mit einer Zeile überein.
- **Nebenbefund:** Auch in den konsistenten Messungen 01 und 02 passen die Prozent-Spalten zeilenweise nicht zu den dBFS-Harmonischen (Streuung 17 bis 41 dB). Die Prozent-Spalten sind daher kein unabhängiger Maßstab für diese Prüfung. Die eigene THD der Spezifikation (aus den dBFS-Harmonischen) ist davon nicht betroffen.
- **Literatur- und Hilfe-Recherche (ohne Messung):** Die REW-Hilfe zum Distortion-Graph definiert die THD in dBFS nicht. Sie nennt nur die Einstellungen "Highest harmonic in THD" und "Distortion figures", die in den exportierten Daten fehlen. Das Tutorial von Brüel & Kjær definiert THD mit einer anderen Bezugsgröße (Leistungssumme der Harmonischen gegen Harmonische plus Fundamentale). Die 1993er Arbeit zu Distortion-Graphen, die REW zitiert, war nicht auffindbar und ist nicht geprüft. Ergebnis: keine Erklärung für 03 bis 09, Ursache bleibt **OFFEN**, bis zur Live-Prüfung unten.

**Live-Prüfung der Anzeigeeinstellung (28.11.2026, Freigabe durch den Projektleiter):** Die REW-Einstellung "Distortion figures" wurde von dem unbekannten Ausgangswert auf "dB relative" umgestellt. Danach stimmt die REW-dBFS-THD mit der Formel aus §6 überein: Messung 03 vorher -96,2 bis -68,7 dB Abweichung, danach 0,0 dB; Messung 07 danach innerhalb -0,10 bis 0,02 dB; Messung 02 danach innerhalb -0,02 bis 0,02 dB. Ableitung: Die Abweichung hängt von dieser Anzeigeeinstellung ab (**ABGELEITET** aus drei Messungen). Der ursprüngliche Wert ist nicht bekannt, die Messungen sind alt und unwichtig, deshalb wurde nicht weiter getestet. Die REW-Einstellung steht seither auf "dB relative". Ausgelesen wurde nur per GET, es wurde nichts an REW geändert außer durch den Projektleiter.

**Live-Prüfung Auswahlzustand (04.12.2026, Anordnung des Projektleiters, Klicks durch den Nutzer):** REW 5.40 Beta 154, API 0.9.9, nur GET auf 127.0.0.1. Acht Messungen waren geladen (REW 5.20.13), die Einstellung „Distortion figures“ wurde nicht verändert. Abgefragt wurde jeweils `unit=dBFS`, `unit=dBr` und `unit=percent` bei ppo = 3. Gerechnet wurde in einem Wegwerfskript außerhalb des Repositorys.

- **Ausgangslage:** Nur die gerade in REW ausgewählte Messung (`mt re`) war konsistent (−0,021 bis 0,019 dB). Bei den anderen sieben wich die dBFS-THD um 58 bis 109 dB ab. `mt li` zeigte genau das Muster vom 28.11.2026 (−96,2 bis −68,7 dB).
- **Eingriff 1:** Der Nutzer hat nur `mt li` in der Messliste ausgewählt. Danach war `mt li` konsistent (−0,030 bis 0,026 dB), die übrigen Messungen blieben unverändert.
- **Eingriff 2 (Wiederholung):** Der Nutzer hat nur `bass` ausgewählt. Danach war `bass` konsistent (−0,019 bis 0,007 dB), die übrigen blieben unverändert.
- **`unit=dBr`:** In allen acht Messungen und in jedem Zustand stimmte die REW-THD mit der eigenen relativen THD auf ±0,001 dB überein, auch dort, wo die dBFS-Spalte falsch war.
- **`unit=percent`:** Die Abweichung zur eigenen THD betrug in allen acht Messungen höchstens 0,04 dB. Das ist mit der Rundung auf drei signifikante Stellen vereinbar.
- **Ableitung (ABGELEITET aus 2 kontrollierten Eingriffen):** Die dBFS-THD-Spalte liefert so lange einen veralteten oder nicht initialisierten Wert, bis die Messung in REW einmal ausgewählt wurde. Die Anzeigeeinstellung ist dafür nicht nötig. Die Prüfung vom 28.11.2026 war vermutlich überlagert: Beim Umstellen und Ansehen werden die Messungen ausgewählt.
- **Folge für das Werkzeug:** Die eigene THD bleibt maßgeblich. `REW_THD_DBFS_INCONSISTENT` bleibt der richtige Schutz. Als unabhängige Gegenprobe eignet sich `unit=dBr`, sie ist nicht vom Auswahlzustand abhängig.
- **Nicht geprüft:** Ob das Auswählen auch Harmonische oder Noise in dBFS verändert, und ob neue Messungen unter REW 5.40 betroffen sind.

**Stufe 3d umgesetzt (04.12.2026, Auftrag des Projektleiters „go“):** `live_check.py` mit dBr-Gegenprobe und Messketten-Momentaufnahme, Spezifikation §14. Live-Lauf gegen REW 5.40 Beta 154 (nur GET): `mt li` (zuvor ausgewählt) und `5` (nicht ausgewählt, dBFS-THD-Spalte falsch) haben je 28 von 31 Punkten verglichen. THD, Harmonische und Noise lagen alle innerhalb ±0,001 dB, keine Flags. Polynome neutral, Full Scale 1,0 V. Dabei BESTÄTIGT: Bei dBr haben Zeilen ohne Harmonische 3 Werte. Der Parser lässt das nur für dBr zu. Nach dem Review (Sonnet): Whitelist nur mit echten Wahrheitswerten, Polynom-Schlüssel nur Ziffern, leere oder ungleich lange Polynome und Full Scale ≤ 0 fail-closed, Kalibrierwerte bei getrennter Kalibrierung je Eingang nicht ausgewertet, THD-Summe im Log-Bereich, Spaltenzuordnung über die Harmonischennummer. 43 neue Tests, insgesamt 487.

**`REW_PRE_540` (04.12.2026, Auftrag des Projektleiters „1“):** Hinweis auf Messungsebene für Messungen, deren `rew_version` nicht als 5.40 oder neuer belegt ist, Spezifikation §14.3. Erledigt damit den Punkt „alte Messungen markieren“ aus Issue #2 für Sweep-Daten. Für die Stepped-, ENOB- und IMD-Korrekturen aus 5.40 gibt es bewusst keinen Hinweis, weil das Werkzeug diese Daten nicht auswertet. 12 neue Tests, insgesamt 499.

**`REW_VERSION_UNKNOWN` (04.12.2026, Projektleiter nach externer Prüfung):** Fehlende oder unbekannte `rew_version` meldet jetzt einen eigenen Hinweis statt `REW_PRE_540`. Grund: „Version unbekannt“ ist nicht „älter als 5.40“. Fail-closed bleibt: In beiden Fällen gilt 5.40 als nicht belegt, gesperrt wird nichts.

**REW-Option „Output level an den Messnamen anhängen“ (04.12.2026):** Vom Nutzer in REW eingeschaltet (BESTÄTIGT durch den Nutzer; per API nicht abfragbar). Sie wirkt nur auf neue Messungen. Das genaue Format des Namenszusatzes ist **OFFEN**, bis eine erste Messung damit vorliegt. Erst dann wird ein Auslesen des Pegels aus dem Titel festgelegt. Bis dahin bleibt die Identität ausschließlich die `uuid`, und der Titel dient nur der Anzeige.
**Abgrenzung (FESTLEGUNG, 04.12.2026):** Der Generatorpegel ist ein **digitaler Ausgangspegel** (dBFS bzw. über Full Scale eine Spannung am Ausgang der Soundkarte). Er ist **kein Schalldruck** am Mikrofon und **keine elektrische Leistung** am Lautsprecher: Dazwischen liegen Lautstärkeregler, Verstärkung, DSP und Raum. Er taugt nur als relativer Wert zwischen Messungen mit unveränderter Kette (z. B. „Ansteuerung gleich“ im Abstandstest), nie als absolute Größe.

## Datengrundlage und Werkzeugstand (Projektleiter Opus, 13.12.2026)

**FESTLEGUNG** auf Grundsatz des Nutzers: Entscheidend ist, welche Daten REW bei der jeweiligen Auswertung tatsächlich verwendet hat. Die Regeln stehen in `CLAUDE.md` unter „Datengrundlage“.

Anlass waren Fälle, in denen ein REW-Wert ohne Beleg seiner Grundlage als Referenz diente. Ein Beispiel in diesem Projekt: Die dBFS-THD hing vom Auswahlzustand ab (04.12.2026). Die REW-API bleibt GET-only. Der Werkzeugstand wird hier nur per GET erfasst.

## Identität einer Messung: UUID nur Sitzungsschlüssel (FESTLEGUNG Projektleiter, 13.12.2026)

**Anlass:** REW 5.40 b154 vergibt beim Laden einer `.mdat` aus REW 5.20, die keine UUID speichert, bei jedem Laden eine neue UUID. Belegt ist das live: dieselbe Messung, drei Ladevorgänge, drei UUIDs. Kopierte oder neu gespeicherte Dateien tragen dagegen gleiche UUIDs.

**Festlegung:**
- REW-UUIDs sind ausschließlich sitzungsgebundene Zugriffsschlüssel.
- Dauerhafte Identität entsteht aus unveränderlicher Quelldatenidentität und nachgewiesener Zuordnung.
- Jede neue Sitzung erfordert eine erneute Validierung.

**Umsetzung:**
- Neues Modul `identity.py`.
- `daten_sha256` = SHA-256 über die SHA-256 der Distortion-Rohantworten (dBFS, percent) und `ppo`. Diese Antworten enthalten keine UUID.
- Jeder Bericht trägt einen Identitätsblock:
  - Einzelbericht und `live_check`: voll, mit Titel und Abrufzeit der Sitzung.
  - Vergleichs- und Kettenbericht: öffentlich, ohne Titel und ohne Abrufzeit. So bleiben die bestehenden Festlegungen „keine Titel oder Pfade“ und „deterministisch“ erhalten.

**Grenzen:**
- Die Distortion-Antwort enthält den Messungstitel. Umbenennen ändert daher `daten_sha256`. Das ist fail-closed: keine Zuordnung, nie eine falsche.
- Der Fingerabdruck gilt für den Abrufweg (ppo, Einheit), nicht für die `.mdat`-Datei selbst. Die Datei-SHA ist per GET-API nicht erreichbar.

Code-Verhalten bei Abruf und Bewertung ist unverändert. GET-only bleibt.

