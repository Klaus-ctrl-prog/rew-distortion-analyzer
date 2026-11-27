"""REW-Verzerrungsanalysator (Paket ``rew_distortion``), Ausbaustufe 1.

Maßgeblich ist ``docs/SPECIFICATION.md`` (Version 1.3). Stufe 1 interpretiert und reproduziert
REW-Daten; sie belegt nicht die absolute physikalische Messgenauigkeit (§1).

Module:
  exceptions   Fehlerklassen mit Spezifikationscodes (§2, §4)
  provenance   RawResponse, SHA-256 über unveränderte Bytes (§3)
  models       Datenmodelle (§3)
  parsers      /version, /measurements, Distortion-Antworten (§2, §4)
  validation   Toleranz B(x), Konsistenz THD/Hn/Noise, Harmonischenprofil (§5, §6)
  quality      Qualitätsregeln NO_HARMONICS, NOISE_LIMITED, HARMONIC_BELOW_NOISE (§6)
"""

__version__ = "0.1.0"
