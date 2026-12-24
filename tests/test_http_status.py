"""HTTP-Status-Bewertung (Spezifikation 1.3, §2). Keine Netzwerkzugriffe."""

import pytest
from rew_distortion.exceptions import (
    InvalidDataLayoutError,
    MeasurementNotFoundError,
    UnexpectedHttpStatusError,
)
from rew_distortion.parsers import check_http_status


def test_200_is_accepted():
    assert check_http_status(200, b"{}") is None


def test_404_with_message_maps_to_measurement_not_found():
    with pytest.raises(MeasurementNotFoundError) as exc:
        check_http_status(404, b'{"message": "Measurement not found"}')
    assert exc.value.code == "MEASUREMENT_NOT_FOUND"


@pytest.mark.parametrize("body", [b"{}", b'{"message": 5}', b"kein json"])
def test_404_without_message_is_layout_error(body):
    with pytest.raises(InvalidDataLayoutError):
        check_http_status(404, body)


@pytest.mark.parametrize("status", [500, 301, 400])
def test_other_status_is_unexpected(status):
    with pytest.raises(UnexpectedHttpStatusError):
        check_http_status(status, b"{}")
