"""Fehlerklassen gemäß Spezifikation 1.3, §2 und §4.

Jede Klasse trägt den Spezifikationscode im Attribut ``code``.
Meldungen enthalten keine Rohdaten, keine Dateipfade und keine Originaltexte aus REW.

Parser-Fehler brechen den Import der betroffenen Messung ab; sie sind keine
Qualitätsregeln im Sinne von §6.

Codes, die die Spezifikation nicht nennt, sind als solche gekennzeichnet:
  - INVALID_DATA_LAYOUT: Strukturfehler, die §4 nicht eigens benennt (z. B. fehlende
    Pflichtfelder der Summary, falscher Typ). Festlegung dieser Implementierung.
  - HTTP_UNEXPECTED: HTTP-Status außer 200 und 404. Festlegung dieser Implementierung.
  - FILE_UNREADABLE, FILE_TOO_LARGE, FILE_NOT_REGULAR, FILE_PATH_REJECTED, UUID_MISMATCH:
    Festlegungen der Stufe 2a (Architektur ``architektur_stufe_2a.md``). Meldungen sind konstant
    und enthalten weder Dateipfade noch Rohdaten.
"""


class RewDistortionError(Exception):
    """Basisklasse. ``code`` ist der Spezifikationscode, ``detail`` eine kurze Meldung ohne
    Rohdaten.
    """

    code: str = "ERROR"

    def __init__(self, detail: str = ""):
        super().__init__(f"{self.code}: {detail}" if detail else self.code)
        self.detail = detail


class UnsupportedTypeError(RewDistortionError):
    """``type`` ist nicht ``THD vs frequency with stimulus sine sweep`` (§4 Regel 1)."""

    code = "UNSUPPORTED_TYPE"


class UnexpectedHeadersError(RewDistortionError):
    """``columnHeaders`` weichen wörtlich von §2.1 ab (§4 Regel 2)."""

    code = "UNEXPECTED_HEADERS"


class InvalidDataLayoutError(RewDistortionError):
    """Strukturfehler: flaches Array, Zeilenlänge außerhalb 4..12, fehlende Pflichtfelder,
    ungültiges JSON.
    """

    code = "INVALID_DATA_LAYOUT"


class InvalidValueError(RewDistortionError):
    """Ungültiger Zahlenwert: nicht endlich, ``freq_hz <= 0``, negativer Prozentwert (§4 Regeln
    3a, 3b).
    """

    code = "INVALID_VALUE"


class UnitMismatchError(RewDistortionError):
    """dBFS- und Prozentabfrage passen nicht zueinander (§4 Regel 4)."""

    code = "UNIT_MISMATCH"


class MeasurementNotFoundError(RewDistortionError):
    """HTTP 404 mit ``{"message": …}`` (§2)."""

    code = "MEASUREMENT_NOT_FOUND"


class UnexpectedHttpStatusError(RewDistortionError):
    """HTTP-Status außer 200 und 404. Festlegung dieser Implementierung (nicht in §2 genannt)."""

    code = "HTTP_UNEXPECTED"


class FileUnreadableError(RewDistortionError):
    """Datei kann nicht gelesen werden (OSError). Festlegung Stufe 2a. Meldung ohne Pfad."""

    code = "FILE_UNREADABLE"


class FileTooLargeError(RewDistortionError):
    """Antwortdatei, Manifest oder Summe überschreitet das Größenlimit. Festlegung Stufe 2a."""

    code = "FILE_TOO_LARGE"


class FileNotRegularError(RewDistortionError):
    """Symlink, Junction, Verzeichnis oder Gerätedatei statt regulärer Datei. Festlegung Stufe
    2a.
    """

    code = "FILE_NOT_REGULAR"


class FilePathRejectedError(RewDistortionError):
    """Manifest-Dateiname verletzt die Pfadregeln. Festlegung Stufe 2a (neuer Code)."""

    code = "FILE_PATH_REJECTED"


class UuidMismatchError(RewDistortionError):
    """UUID von Manifest, Summary, Liste oder Endpunktpfad stimmt nicht überein. Festlegung Stufe
    2a.
    """

    code = "UUID_MISMATCH"


class ApiUnavailableError(RewDistortionError):
    """REW-API nicht erreichbar oder Timeout. Festlegung Stufe 2b. Meldung ohne URL."""

    code = "API_UNAVAILABLE"


class ApiRedirectRejectedError(RewDistortionError):
    """REW-API antwortet mit Weiterleitung; Weiterleitungen sind verboten. Festlegung Stufe 2b."""

    code = "API_REDIRECT_REJECTED"
