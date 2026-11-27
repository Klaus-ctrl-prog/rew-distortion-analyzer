"""Parser für /version (Spezifikation 1.3, §2)."""

import pytest
from rew_distortion.exceptions import InvalidDataLayoutError, InvalidValueError
from rew_distortion.parsers.version import parse_version


def test_returns_message():
    assert parse_version(b'{"message": "5.40 Beta 135 API 0.9.8"}') == "5.40 Beta 135 API 0.9.8"


def test_valid_values_optional_list_of_strings_accepted():
    assert parse_version(b'{"message": "m", "validValues": ["a", "b"]}') == "m"


@pytest.mark.parametrize("raw", [
    b'{"validValues": []}',                       # message fehlt
    b'{"message": 5}',                            # message kein String
    b'{"message": "m", "extra": 1}',              # nicht dokumentiertes Feld
    b'{"message": "m", "validValues": "x"}',      # validValues kein Array
    b'{"message": "m", "validValues": [1]}',      # validValues kein Array von Strings
    b'["message"]',                               # kein Objekt
])
def test_structural_errors(raw):
    with pytest.raises(InvalidDataLayoutError):
        parse_version(raw)


def test_duplicate_keys_rejected():
    with pytest.raises(InvalidDataLayoutError):
        parse_version(b'{"message": "a", "message": "b"}')


def test_nonfinite_literal_in_unknown_field_is_layout_error():
    """Unbekanntes Feld ist ein Strukturfehler (Festlegung), unabhängig vom Wert."""
    with pytest.raises(InvalidDataLayoutError):
        parse_version(b'{"message": "m", "x": NaN}')


def test_invalid_utf8_rejected():
    with pytest.raises(InvalidDataLayoutError):
        parse_version(b'{"message": "\xff"}')
