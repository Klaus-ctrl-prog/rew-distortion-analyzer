"""Dauerhafte Identität (FESTLEGUNG 13.12.2026): UUID nur Sitzungsschlüssel, Daten-SHA-256
sitzungsunabhängig.
"""

from dataclasses import replace

from rew_distortion.identity import UUID_ROLLE, data_fingerprint, durable_identity
from rew_distortion.models import DistortionCurve, DistortionPoint, MeasurementRef
from synthetic import make_source, raw

UUID_A = "11111111-1111-4111-8111-111111111111"
UUID_B = "22222222-2222-4222-8222-222222222222"
PTS = (
    DistortionPoint(
        freq_hz=1000.0,
        fund_dbfs=-10.0,
        noise_dbfs=-100.0,
        rew_thd_pct=1.0,
        rew_noise_pct=0.0,
        rew_thd_dbfs_raw=0.0,
        harmonics_dbfs={2: -60.0},
        rew_harmonics_pct={2: 1.0},
    ),
)


def _curve(uuid, dbfs_body=b"{}", ppo=3):
    src = make_source(title_uuid=uuid, ppo=ppo)
    src = replace(
        src,
        raw_distortion_dbfs=raw(f"/measurements/{uuid}/distortion?unit=dBFS&ppo={ppo}", dbfs_body),
    )
    return DistortionCurve(ref=MeasurementRef(uuid, "titel"), source=src, points=PTS)


def test_same_data_new_session_uuid_gives_same_fingerprint():
    """Neues Laden in REW 5.20 vergibt eine neue UUID; die Daten bleiben gleich."""
    assert data_fingerprint(_curve(UUID_A)) == data_fingerprint(_curve(UUID_B))


def test_different_data_same_uuid_gives_different_fingerprint():
    """Gleiche UUID (kopierte Datei, andere Sitzung) beweist keine gleichen Daten."""
    assert data_fingerprint(_curve(UUID_A)) != data_fingerprint(
        _curve(UUID_A, dbfs_body=b'{"x": 1}')
    )


def test_fingerprint_depends_on_ppo():
    assert data_fingerprint(_curve(UUID_A, ppo=3)) != data_fingerprint(_curve(UUID_A, ppo=6))


def test_public_identity_has_no_title_or_session_time():
    ident = durable_identity(_curve(UUID_A), public=True)
    assert "title" not in ident and "sitzung_abruf_utc" not in ident
    assert ident["uuid_rolle"] == UUID_ROLLE and len(ident["daten_sha256"]) == 64


def test_full_identity_names_session():
    ident = durable_identity(_curve(UUID_A))
    assert ident["title"] == "titel" and ident["sitzung_abruf_utc"]
