"""Stufe 4: Messketten-Prüfung (Spezifikation §13). Nur synthetische Kurven mit bekannter
Ursache.
"""

import dataclasses
import json
import math
import random

import pytest
from rew_distortion.analysis import analyze_curve
from rew_distortion.chain_check import (
    INCONCLUSIVE,
    MIC_DISTORTION_DOMINANT,
    NOISE_LIMITED_RESULT,
    NOT_DISTINGUISHABLE,
    SPEAKER,
    build_chain_report,
    distance_test,
    eid_relative_db,
    fund_at,
    fundamental_dip_points,
    main,
    summarize,
)
from rew_distortion.models import DistortionPoint, MeasurementRef, UserInput

from synthetic import make_source
from test_compare_multi import _dir

GRID = [100.0 * 2 ** (k / 3) for k in range(16)]  # 100 Hz … 3,2 kHz, ppo = 3
DRIVE = -20.0
SPK_REL = {2: -40.0, 3: -50.0}  # Lautsprecherklirr relativ zur Grundwelle (an der Quelle)
NOISE = -140.0


def _room(seed, spread_db):
    rnd = random.Random(seed)
    return {f: rnd.uniform(-spread_db, spread_db) for f in GRID}


def _transfer(room, offset_db):
    return lambda f: offset_db + _interp(room, f)


def _interp(table, f):
    fs = sorted(table)
    if f <= fs[0]:
        return table[fs[0]]
    if f >= fs[-1]:
        return table[fs[-1]]
    for a, b in zip(fs, fs[1:], strict=False):
        if a <= f <= b:
            w = (math.log(f) - math.log(a)) / (math.log(b) - math.log(a))
            return table[a] + w * (table[b] - table[a])
    raise AssertionError


def _curve(uuid, transfer, *, mic_rel=None, mic_ref_db=-30.0, spk=True, noise=NOISE):
    """Grundwelle = Ansteuerung + H(f). Lautsprecherklirr läuft über H(n·f); Mikrofonklirr entsteht
    am
    Mikrofon und wächst mit (n−1) dB je dB Schalldruck (schwache Nichtlinearität)."""
    pts = []
    for f in GRID:
        fund = DRIVE + transfer(f)
        harm = {}
        for n in (2, 3):
            parts = []
            if spk:
                parts.append(DRIVE + SPK_REL[n] + transfer(n * f))
            if mic_rel is not None:
                parts.append(fund + mic_rel[n] + (n - 1) * (fund - mic_ref_db))
            harm[n] = 10 * math.log10(sum(10 ** (p / 10) for p in parts))
        pts.append(
            DistortionPoint(
                freq_hz=f,
                fund_dbfs=fund,
                noise_dbfs=noise,
                rew_thd_pct=1.0,
                rew_noise_pct=0.0,
                rew_thd_dbfs_raw=0.0,
                harmonics_dbfs=harm,
                rew_harmonics_pct={n: 1.0 for n in harm},
            )
        )
    return analyze_curve(
        MeasurementRef(uuid, "synth"), make_source(), tuple(pts), UserInput(), 20.0
    )


def _verdicts(results, n=None):
    return {r.verdict for r in results if n is None or r.harmonic == n}


class TestDistanceTest:
    def test_speaker_distortion_with_different_room_is_speaker(self):
        far = _curve("f", _transfer(_room(1, 4.0), 0.0))
        near = _curve("n", _transfer(_room(2, 4.0), 6.0))
        res = distance_test(near, far)
        assert MIC_DISTORTION_DOMINANT not in _verdicts(res)
        assert SPEAKER in _verdicts(res)
        assert INCONCLUSIVE not in _verdicts(res)
        assert summarize(res)["overall"] == SPEAKER

    def test_mic_distortion_is_detected(self):
        far = _curve("f", _transfer(_room(1, 2.0), 0.0), spk=False, mic_rel={2: -40.0, 3: -50.0})
        near = _curve("n", _transfer(_room(1, 2.0), 6.0), spk=False, mic_rel={2: -40.0, 3: -50.0})
        res = distance_test(near, far)
        assert MIC_DISTORTION_DOMINANT in _verdicts(res, 2)
        assert SPEAKER not in _verdicts(res)
        assert summarize(res)["overall"] == MIC_DISTORTION_DOMINANT

    def test_small_level_step_is_not_distinguishable(self):
        far = _curve("f", _transfer(_room(1, 0.0), 0.0))
        near = _curve("n", _transfer(_room(1, 0.0), 1.0))
        res = distance_test(near, far, harmonics=(2,))
        assert _verdicts(res) <= {NOT_DISTINGUISHABLE, "OUTSIDE_RANGE"}
        assert summarize(res)["overall"] == INCONCLUSIVE

    def test_harmonic_below_noise_is_noise_limited(self):
        far = _curve("f", _transfer(_room(1, 0.0), 0.0), noise=-30.0)
        near = _curve("n", _transfer(_room(1, 0.0), 6.0))
        assert _verdicts(distance_test(near, far)) == {NOISE_LIMITED_RESULT}

    def test_mixed_source_is_inconclusive_not_speaker(self):
        # Lautsprecher- und Mikrofonklirr gleich stark: weder die eine noch die andere Hypothese
        # passt.
        far = _curve(
            "f", _transfer(_room(1, 0.0), 0.0), mic_rel={2: -40.0, 3: -50.0}, mic_ref_db=-20.0
        )
        near = _curve(
            "n", _transfer(_room(1, 0.0), 6.0), mic_rel={2: -40.0, 3: -50.0}, mic_ref_db=-20.0
        )
        res = distance_test(near, far, harmonics=(2,))
        assert SPEAKER not in _verdicts(res)

    def test_band_limits_points(self):
        far = _curve("f", _transfer(_room(1, 0.0), 0.0))
        near = _curve("n", _transfer(_room(1, 0.0), 6.0))
        res = distance_test(near, far, band_hz=(300.0, 600.0))
        assert res and all(300.0 <= r.freq_hz <= 600.0 for r in res)

    def test_invalid_repeatability_raises(self):
        c = _curve("f", _transfer(_room(1, 0.0), 0.0))
        with pytest.raises(ValueError):
            distance_test(c, c, repeatability_db=0.0)


class TestFundamentalDip:
    def test_eid_recovers_speaker_distortion_despite_room(self):
        c = _curve("f", _transfer(_room(3, 8.0), 0.0))
        for p in c.points:
            if 3 * p.freq_hz <= GRID[-1]:
                assert eid_relative_db(c, p, 2) == pytest.approx(SPK_REL[2], abs=1e-9)
                assert eid_relative_db(c, p, 3) == pytest.approx(SPK_REL[3], abs=1e-9)

    def test_dip_at_fundamental_is_flagged_only_there(self):
        room = {f: 0.0 for f in GRID}
        dip_f = GRID[5]
        room[dip_f] = -12.0
        c = _curve("f", _transfer(room, 0.0))
        flagged = {d["freq_hz"] for d in fundamental_dip_points(c, harmonics=(2,))}
        assert dip_f in flagged
        # Der Dip bei dip_f wirkt auch als Übertragungsweg der H2 von dip_f/2.
        assert flagged <= {dip_f, GRID[2]}

    def test_flat_transfer_has_no_flag(self):
        c = _curve("f", _transfer({f: 0.0 for f in GRID}, 0.0))
        assert fundamental_dip_points(c) == []

    def test_fund_at_outside_grid_is_none(self):
        c = _curve("f", _transfer({f: 0.0 for f in GRID}, 0.0))
        assert fund_at(c.points, GRID[-1] * 2) is None
        assert fund_at(c.points, GRID[0] / 2) is None


class TestReportAndCli:
    def test_report_has_no_titles(self):
        far = _curve("f", _transfer(_room(1, 4.0), 0.0))
        near = _curve("n", _transfer(_room(2, 4.0), 6.0))
        text = json.dumps(build_chain_report(near, far))
        assert "synth" not in text
        report = json.loads(text)
        assert report["n_common_freqs"] == len(GRID)
        assert {"near", "far"} == set(report["fundamental_dip"])

    ROWS = [
        [200.0, -6.0, -40.0, -90.0, -46.0, -56.0],
        [400.0, -8.0, -40.0, -90.0, -46.0, -56.0],
        [800.0, -10.0, -40.0, -90.0, -48.0, -58.0],
        [1200.0, -10.0, -40.0, -90.0, -48.0, -58.0],
    ]
    ROWS_NEAR = [
        [200.0, 0.0, -40.0, -90.0, -40.0, -50.0],
        [400.0, -2.0, -40.0, -90.0, -40.0, -50.0],
        [800.0, -4.0, -40.0, -90.0, -42.0, -52.0],
        [1200.0, -4.0, -40.0, -90.0, -42.0, -52.0],
    ]
    PCT = [
        [200.0, 90.0, 1.0, 0.01, 0.9, 0.3],
        [400.0, 90.0, 1.0, 0.01, 0.9, 0.3],
        [800.0, 90.0, 1.0, 0.01, 0.9, 0.3],
        [1200.0, 90.0, 1.0, 0.01, 0.9, 0.3],
    ]

    def _dirs(self, tmp_path):
        far = _dir(tmp_path / "far", "00000000-0000-4000-8000-000000000021", self.ROWS, self.PCT)
        near = _dir(
            tmp_path / "near", "00000000-0000-4000-8000-000000000022", self.ROWS_NEAR, self.PCT
        )
        return near, far

    def test_cli_file_mode_deterministic_and_offline(self, tmp_path, monkeypatch):
        import http.client
        import socket

        def _forbidden(*_a, **_k):
            raise AssertionError("Netzwerkzugriff im Dateipfad")

        monkeypatch.setattr(http.client.HTTPConnection, "request", _forbidden)
        monkeypatch.setattr(socket.socket, "connect", _forbidden)
        near, far = self._dirs(tmp_path)
        o1, o2 = tmp_path / "o1", tmp_path / "o2"
        assert main(["--near", near, "--far", far, "--out", str(o1)]) == 0
        assert main(["--near", near, "--far", far, "--out", str(o2)]) == 0
        for name in ("messkette.json", "messkette.md"):
            assert (o1 / name).read_bytes() == (o2 / name).read_bytes()
        text = (o1 / "messkette.json").read_text(encoding="utf-8")
        assert str(tmp_path) not in text and "synthetisch" not in text
        # Nah: Grundwelle +6 dB, H2/H3 relativ unverändert → Lautsprecher (H2 bei 200/400 Hz).
        h2 = [
            p
            for p in json.loads(text)["distance_test"]["points"]
            if p["harmonic"] == 2 and p["freq_hz"] == 200.0
        ]
        assert h2[0]["verdict"] == SPEAKER

    @pytest.mark.parametrize(
        "argv,code",
        [
            (["--near", "a", "--far-uuid", "00000000-0000-4000-8000-000000000001"], 2),
            (["--near", "a"], 2),
            (["--near-uuid", "kein-uuid", "--far-uuid", "00000000-0000-4000-8000-000000000001"], 2),
            (["--near", "a", "--far", "b", "--port", "4735"], 2),
            (["--near", "a", "--far", "b", "--repeatability-db", "0"], 2),
            (["--near", "a", "--far", "b", "--band", "600", "300"], 2),
        ],
    )
    def test_cli_input_errors_before_any_request(self, tmp_path, argv, code):
        assert main([*argv, "--out", str(tmp_path / "o")]) == code
        assert not (tmp_path / "o").exists()

    def test_cli_refuses_output_under_fixtures(self, tmp_path):
        near, far = self._dirs(tmp_path)
        assert main(["--near", near, "--far", far, "--out", str(tmp_path / "fixtures" / "x")]) == 2


def test_chain_check_source_has_no_write_methods():
    from pathlib import Path

    src = (
        Path(__file__).resolve().parent.parent / "src" / "rew_distortion" / "chain_check.py"
    ).read_text(encoding="utf-8")
    for word in ("POST", "PUT", "DELETE", "urlopen", "http.client"):
        assert word not in src


# --- Wartung 04.12.2026: main() im UUID-Modus (nur Mock-Opener) und Fehler beim Speichern ---

from rew_distortion import chain_check  # noqa: E402
from rew_distortion.sources import rew_api  # noqa: E402
from rew_distortion.sources.file_loader import _endpoint_paths  # noqa: E402
from rew_distortion.sources.rew_api import DEFAULT_PORT  # noqa: E402
from test_compare_multi import VERSION  # noqa: E402
from test_rew_api import FakeOpener  # noqa: E402

from synthetic import distortion_bytes, summary_bytes  # noqa: E402

U_FAR = "00000000-0000-4000-8000-000000000021"
U_NEAR = "00000000-0000-4000-8000-000000000022"
API = f"http://127.0.0.1:{DEFAULT_PORT}"


def _rows():
    c = TestReportAndCli
    return c.ROWS, c.ROWS_NEAR, c.PCT


def _patch_api(monkeypatch):
    rows_far, rows_near, pct = _rows()
    table, entries = {}, {}
    for uuid, rows in ((U_FAR, rows_far), (U_NEAR, rows_near)):
        entries[str(len(entries) + 1)] = {"uuid": uuid, "title": "synthetisch"}
        bodies = {
            "summary": summary_bytes(uuid=uuid),
            "distortion_dbfs": distortion_bytes(rows, "dBFS"),
            "distortion_pct": distortion_bytes(pct, "percent"),
        }
        for role, path in _endpoint_paths(uuid).items():
            if role in bodies:
                table[API + path] = (200, bodies[role])
    listing = json.dumps(entries).encode("utf-8")
    for uuid in (U_FAR, U_NEAR):
        table[API + _endpoint_paths(uuid)["version"]] = (200, VERSION)
        table[API + _endpoint_paths(uuid)["measurement_list"]] = (200, listing)
    opener = FakeOpener(table)
    monkeypatch.setattr(rew_api, "_default_opener", lambda: opener)
    return opener


def _file_dirs(tmp_path):
    rows_far, rows_near, pct = _rows()
    return _dir(tmp_path / "near", U_NEAR, rows_near, pct), _dir(
        tmp_path / "far", U_FAR, rows_far, pct
    )


def test_cli_uuid_mode_equals_file_mode_and_uses_only_get_on_localhost(tmp_path, monkeypatch):
    opener = _patch_api(monkeypatch)
    api_out, file_out = tmp_path / "api", tmp_path / "file"
    assert main(["--near-uuid", U_NEAR, "--far-uuid", U_FAR, "--out", str(api_out)]) == 0
    near, far = _file_dirs(tmp_path)
    assert main(["--near", near, "--far", far, "--out", str(file_out)]) == 0
    for name in ("messkette.json", "messkette.md"):
        assert (api_out / name).read_bytes() == (file_out / name).read_bytes()
    assert opener.requests and all(m == "GET" for m, _, _ in opener.requests)
    assert all(u.startswith("http://127.0.0.1:") for _, u, _ in opener.requests)


def test_cli_uuid_mode_fetch_failure_aborts_without_output(tmp_path, monkeypatch, capsys):
    opener = _patch_api(monkeypatch)
    opener.table[API + _endpoint_paths(U_FAR)["distortion_dbfs"]] = OSError()
    out = tmp_path / "o"
    assert main(["--near-uuid", U_NEAR, "--far-uuid", U_FAR, "--out", str(out)]) == 1
    err = capsys.readouterr().err
    assert "API_UNAVAILABLE" in err and "127.0.0.1" not in err and str(tmp_path) not in err
    assert not out.exists()


def test_cli_uuid_mode_same_measurement_before_any_request(tmp_path, monkeypatch, capsys):
    opener = _patch_api(monkeypatch)
    assert main(["--near-uuid", U_NEAR, "--far-uuid", U_NEAR, "--out", str(tmp_path / "o")]) == 2
    assert "SAME_MEASUREMENT" in capsys.readouterr().err and opener.requests == []


def test_cli_uuid_mode_rejects_uppercase_uuid_before_any_request(tmp_path, monkeypatch, capsys):
    """REW liefert UUIDs klein; Grossbuchstaben gelten als Formatfehler (live bestaetigt
    04.12.2026).
    """
    opener = _patch_api(monkeypatch)
    upper = "0000000A-0000-4000-8000-00000000002B"
    assert main(["--near-uuid", U_NEAR, "--far-uuid", upper, "--out", str(tmp_path / "o")]) == 2
    assert "UUID_FORMAT" in capsys.readouterr().err and opener.requests == []


def test_cli_uuid_mode_rejects_port_out_of_range_before_any_request(tmp_path, monkeypatch, capsys):
    opener = _patch_api(monkeypatch)
    assert (
        main(
            [
                "--near-uuid",
                U_NEAR,
                "--far-uuid",
                U_FAR,
                "--port",
                "70000",
                "--out",
                str(tmp_path / "o"),
            ]
        )
        == 2
    )
    assert "PORT_RANGE" in capsys.readouterr().err and opener.requests == []


def test_cli_same_measurement_detected_after_loading(tmp_path, capsys):
    rows_far, _, pct = _rows()
    a = _dir(tmp_path / "a", U_FAR, rows_far, pct)
    b = _dir(tmp_path / "b", U_FAR, rows_far, pct)
    assert main(["--near", a, "--far", b, "--out", str(tmp_path / "o")]) == 2
    assert "SAME_MEASUREMENT" in capsys.readouterr().err and not (tmp_path / "o").exists()


def test_cli_out_is_existing_file_reports_without_path(tmp_path, capsys):
    near, far = _file_dirs(tmp_path)
    out = tmp_path / "belegt"
    out.write_text("x", encoding="utf-8")
    assert main(["--near", near, "--far", far, "--out", str(out)]) == 1
    err = capsys.readouterr().err
    assert "Ausgabe nicht schreibbar" in err and str(tmp_path) not in err
    assert out.read_text(encoding="utf-8") == "x"


def test_cli_output_file_not_writable_reports_without_path(tmp_path, capsys):
    near, far = _file_dirs(tmp_path)
    out = tmp_path / "o"
    (out / "messkette.md").mkdir(parents=True)  # Zieldatei ist ein Verzeichnis -> open() scheitert
    assert main(["--near", near, "--far", far, "--out", str(out)]) == 1
    err = capsys.readouterr().err
    assert "Ausgabe nicht schreibbar" in err and str(tmp_path) not in err


def test_cli_invalid_value_in_report_build(tmp_path, monkeypatch, capsys):
    near, far = _file_dirs(tmp_path)

    def _boom(*_a, **_k):
        raise ValueError(str(tmp_path))

    monkeypatch.setattr(chain_check, "build_chain_report", _boom)
    assert main(["--near", near, "--far", far, "--out", str(tmp_path / "o")]) == 1
    err = capsys.readouterr().err
    assert "INVALID_VALUE" in err and str(tmp_path) not in err and not (tmp_path / "o").exists()


def test_cli_uuid_mode_incomplete_before_any_request(tmp_path, monkeypatch, capsys):
    opener = _patch_api(monkeypatch)
    assert main(["--near-uuid", U_NEAR, "--out", str(tmp_path / "o")]) == 2
    assert "MODE_INCOMPLETE" in capsys.readouterr().err and opener.requests == []


def test_report_names_measurement_hints_and_version_mix():
    near = _curve("00000000-0000-4000-8000-0000000000a1", lambda f: 0.0)
    far = _curve("00000000-0000-4000-8000-0000000000a2", lambda f: -10.0)
    old = dataclasses.replace(far.source, rew_version="V5.20.13")
    far = dataclasses.replace(far, source=old, quality_flags=("REW_PRE_540",))
    report = chain_check.build_chain_report(near, far)
    assert report["near_measurement_flags"] == list(near.quality_flags)
    assert report["far_measurement_flags"] == ["REW_PRE_540"]
    assert report["comparison_flags"] == ["VERSION_MIX"]
    text = chain_check.to_markdown(report)
    assert "fern: REW_PRE_540 · zum Vergleich: VERSION_MIX" in text
