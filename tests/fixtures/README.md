# Fixtures

**Stand:** Die 19 Git-Kandidaten des Erfassungslaufs `capture_20261127T112555906373Z`
liegen unter `capture_20261127T112555906373Z/`. Sie wurden offline auf Basis der gesicherten
Rohbytes übernommen (keine erneute REW-Abfrage). Das Manifest des Laufs und die
Prüfbescheinigung `offline_recheck.json` liegen daneben.

## Aufteilung (Spezifikation 1.3, §8.1; Entscheidung D1/D2)

- **Git (19):** `/version` sowie 9 × Distortion dBFS und 9 × Distortion percent (ppo = 3).
  Die Dateien liegen unter `git_candidates/` als `.body` (unveränderte Bytes) mit `.meta.json`.
- **Nur lokal (10):** `/measurements` und 9 × `/measurements/{uuid}`. Sie enthalten
  lokale Pfadangaben und werden nicht ins Repository übernommen. Eine Anonymisierung der
  Originale ist unzulässig.

## Regeln

- `raw_bytes` sind die **unverändert empfangenen** Antwortbytes; `raw_sha256` ist der
  SHA-256 darüber. Nie neu serialisieren oder umformatieren.
- Git behandelt alle Dateien in diesem Verzeichnis als Binärdaten (`.gitattributes`),
  ausgenommen diese README.
- Abweichungen von den Regressionswerten (§8.2, §8.3) werden zuerst auf ihre Ursache
  geprüft, bevor ein Wert geändert wird.
