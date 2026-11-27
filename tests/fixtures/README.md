# Fixtures

**Stand: noch keine Fixtures angelegt.** Das Anlegen erfordert neue GET-Abrufe der
REW-API und eine gesonderte Freigabe (Spezifikation 1.3, §8.1 und §10).

## Regeln für künftige Fixtures (Spezifikation §3, §8.1)

- Je Antwort ein `RawResponse`: `request_path` (inkl. Query), `http_status`,
  `fetched_at_utc`, `byte_length`, `raw_bytes`, `raw_sha256`.
- `raw_bytes` sind die **unverändert empfangenen** Antwortbytes; `raw_sha256` ist der
  SHA-256 darüber. Nie neu serialisieren oder umformatieren.
- Umfang: `/version`, `/measurements`, je Messung Summary sowie Distortion mit
  `unit=dBFS&ppo=3` und `unit=percent&ppo=3`.
- Git behandelt alle Dateien in diesem Verzeichnis als Binärdaten (`.gitattributes`),
  ausgenommen diese README.
- Für eine Veröffentlichung werden die Pfadfelder (`containingFilePath`, `micCalPath`,
  `soundcardCalPath`) getrennt anonymisiert; `raw_sha256` bleibt der Hash der Rohbytes.
- Die vorläufigen Regressionswerte (§8.2, §8.3) müssen aus den Fixtures unverändert
  reproduziert werden; bei Abweichung erst die Ursache klären.
