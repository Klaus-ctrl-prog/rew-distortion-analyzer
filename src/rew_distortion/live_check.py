"""Stufe 3d (Version 1.5, nicht freigegeben): Live-Zusatzprüfungen gegen die lokale REW-API.

1. **dBr-Gegenprobe:** ``GET /measurements/{uuid}/distortion?unit=dBr&ppo=3``. REW liefert die
   dBFS-THD-Spalte veraltet, solange die Messung in REW nicht ausgewählt wurde (DECISIONS.md,
   Live-Prüfung 04.12.2026). Die dBr-Abfrage war davon unabhängig und stimmte auf ±0,001 dB.
   Verglichen werden die REW-THD (dBr) und jede Harmonische (dBr) mit den eigenen relativen Werten
   aus den dBFS-Harmonischen: ``10·log10(Σ 10^(Hn/10)) − Fundamental``; ebenso Noise.
   Ohne Harmonische liefert REW bei dBr nur ``[freq, fund, noise]`` (BESTÄTIGT, live).
2. **Momentaufnahme der Messkette:** Eingangs-/Ausgangs-Polynom, Full-Scale-Spannung des Generators
   und Kalibrierwerte des Eingangs. Das sind die **aktuellen** REW-Einstellungen zum
   Abfragezeitpunkt,
   keine Eigenschaften der Messung. Sie gelten für eine Messung nur, wenn sie direkt bei der
   Messung abgefragt werden.

Nur GET auf 127.0.0.1 (Opener und Grenzen aus ``sources.rew_api``). Pfade (``calFilePath``) und
Gerätenamen werden nicht übernommen.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping
from datetime import datetime, timezone

from .identity import durable_identity
from .exceptions import InvalidDataLayoutError, InvalidValueError, UnitMismatchError
from .models import DistortionCurve
from .numeric import is_finite_number
from .parsers import check_http_status, load_json
from .parsers.distortion import DistortionTable, parse_distortion
from .parsers.measurements import _UUID
from .sources.assemble import PPO
from .sources.file_loader import MAX_FILE_BYTES
from .sources.rew_api import DEFAULT_PORT, HOST, _default_opener, _send

# FESTLEGUNG (Arbeitswert): REW rundet dBr auf 0,001 dB, beobachtet wurden höchstens 0,001 dB.
DEFAULT_DBR_TOLERANCE_DB = 0.05
REW_THD_DBR_INCONSISTENT = "REW_THD_DBR_INCONSISTENT"
REW_HARMONIC_DBR_INCONSISTENT = "REW_HARMONIC_DBR_INCONSISTENT"
REW_NOISE_DBR_INCONSISTENT = "REW_NOISE_DBR_INCONSISTENT"
POLYNOMIAL_ACTIVE = "POLYNOMIAL_ACTIVE"
SETTINGS_AT_QUERY_TIME = "SETTINGS_AT_QUERY_TIME"
_POLY_KEY = re.compile(r"[0-9]{1,6}")

SETTINGS_PATHS = {
    "input_polynomial": "/audio/input-distortion-compensation-polynomial",
    "output_polynomial": "/audio/output-distortion-compensation-polynomial",
    "full_scale_vrms": "/generator/full-scale-vrms",
    "input_cal": "/audio/input-cal",
}


def dbr_path(uuid: str, ppo: int = PPO) -> str:
    return f"/measurements/{uuid}/distortion?unit=dBr&ppo={ppo}"


def _check_port(port: object) -> None:
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise InvalidValueError("Port ungültig")


def _get_json(opener, port: int, path: str):
    status, body = _send(opener, f"http://{HOST}:{port}{path}", MAX_FILE_BYTES)
    check_http_status(status, body)
    return body


def fetch_dbr(uuid: str, *, port: int = DEFAULT_PORT, opener=None) -> DistortionTable:
    """Lädt die dBr-Abfrage einer Messung (nur GET) und parst sie."""
    if not isinstance(uuid, str) or not _UUID.fullmatch(uuid):
        raise InvalidValueError("UUID-Format ungültig")
    _check_port(port)
    body = _get_json(opener or _default_opener(), port, dbr_path(uuid))
    return parse_distortion(body, "dBr")


def _own_relative_thd_db(harmonics_dbfs: Mapping[int, float], fund_dbfs: float) -> float:
    """Leistungssumme im Log-Bereich (kein Über- oder Unterlauf bei extremen dB-Werten)."""
    top = max(harmonics_dbfs.values())
    return (
        top
        + 10 * math.log10(sum(10 ** ((h - top) / 10) for h in harmonics_dbfs.values()))
        - fund_dbfs
    )


def dbr_crosscheck(
    curve: DistortionCurve, dbr: DistortionTable, *, tolerance_db: float = DEFAULT_DBR_TOLERANCE_DB
) -> dict:
    """Vergleicht die REW-dBr-Werte mit den eigenen relativen Werten aus den dBFS-Harmonischen.

    Frequenzen und Zeilenlängen müssen exakt zur Kurve passen (sonst UNIT_MISMATCH).
    Zeilen ohne Harmonische werden gezählt, aber nicht verglichen.
    """
    if not (is_finite_number(tolerance_db) and tolerance_db > 0):
        raise InvalidValueError("Toleranz muss endlich und > 0 sein")
    if dbr.unit != "dBr":
        raise ValueError("dbr_crosscheck erwartet eine dBr-Tabelle")
    if len(dbr.rows) != len(curve.points):
        raise UnitMismatchError()
    points = []
    thd_devs: list[float] = []
    harm_devs: list[float] = []
    noise_devs: list[float] = []
    for p, row in zip(curve.points, dbr.rows, strict=False):
        n_harm = 0 if len(row) == 3 else len(row) - 4
        # Spalte 4 + (n − 2) gehört zu Hn; verlangt wird die lückenlose Menge {2..k} (§4 Regel 3).
        if row[0] != p.freq_hz or set(p.harmonics_dbfs) != set(range(2, 2 + n_harm)):
            raise UnitMismatchError()
        # Noise steht bei dBr ohne Harmonische an Position 2, sonst an Position 3.
        noise_dev = row[2 if len(row) == 3 else 3] - (p.noise_dbfs - p.fund_dbfs)
        noise_devs.append(noise_dev)
        flags = [] if abs(noise_dev) <= tolerance_db else [REW_NOISE_DBR_INCONSISTENT]
        if not p.harmonics_dbfs:
            points.append(
                {
                    "freq_hz": p.freq_hz,
                    "compared": False,
                    "noise_dev_db": round(noise_dev, 4),
                    "flags": flags,
                }
            )
            continue
        own = _own_relative_thd_db(p.harmonics_dbfs, p.fund_dbfs)
        thd_dev = row[2] - own
        thd_devs.append(thd_dev)
        if not abs(thd_dev) <= tolerance_db:
            flags.append(REW_THD_DBR_INCONSISTENT)
        worst = 0.0
        for n in sorted(p.harmonics_dbfs):
            dev = row[4 + n - 2] - (p.harmonics_dbfs[n] - p.fund_dbfs)
            harm_devs.append(dev)
            worst = max(worst, abs(dev))
        if not worst <= tolerance_db:
            flags.append(REW_HARMONIC_DBR_INCONSISTENT)
        points.append({
            "freq_hz": p.freq_hz,
            "compared": True,
            "thd_dbr_rew": row[2],
            "thd_dbr_own": round(own, 4),
            "thd_dev_db": round(thd_dev, 4),
            "harmonic_max_abs_dev_db": round(worst, 4),
            "noise_dev_db": round(noise_dev, 4),
            "flags": flags,
        })

    def _range(values: list[float]):
        return [round(min(values), 4), round(max(values), 4)] if values else None

    return {
        "uuid": curve.ref.uuid,
        "tolerance_db": tolerance_db,
        "points_total": len(points),
        "points_compared": sum(pt["compared"] for pt in points),
        "thd_dev_range_db": _range(thd_devs),
        "harmonic_dev_range_db": _range(harm_devs),
        "noise_dev_range_db": _range(noise_devs),
        "inconsistent_points": sum(bool(pt["flags"]) for pt in points),
        "points": points,
    }


def _polynomial_view(doc) -> dict:
    if not isinstance(doc, dict) or not isinstance(doc.get("compensations"), dict):
        raise InvalidDataLayoutError("Polynom: compensations fehlt")
    if not doc["compensations"]:
        raise InvalidDataLayoutError("Polynom: compensations leer")
    out = {}
    for key, comp in doc["compensations"].items():
        # Schlüssel sind Eingangsindex bzw. Abtastrate; alles andere (z. B. Namen, Pfade) wird
        # abgelehnt.
        if not (isinstance(key, str) and _POLY_KEY.fullmatch(key)) or not isinstance(comp, dict):
            raise InvalidDataLayoutError("Polynom: Schlüssel oder Eintrag ungültig")
        coeffs, phases = comp.get("polyCoefficients"), comp.get("polyPhases")
        if not (
            isinstance(coeffs, list)
            and isinstance(phases, list)
            and coeffs
            and len(coeffs) == len(phases)
            and all(is_finite_number(x) for x in coeffs + phases)
        ):
            raise InvalidDataLayoutError("Polynom: Koeffizienten ungültig")
        neutral = coeffs == [1.0] or (
            len(coeffs) >= 1 and coeffs[0] == 1.0 and all(c == 0 for c in coeffs[1:])
        )
        out[key] = {
            "coefficients": [float(x) for x in coeffs],
            "phases": [float(x) for x in phases],
            "neutral": bool(neutral and all(x == 0 for x in phases)),
        }
    return out


def _input_cal_view(doc) -> dict:
    """Whitelist: keine Pfade, keine Gerätenamen."""
    if not isinstance(doc, dict):
        raise InvalidDataLayoutError("input-cal: kein Objekt")
    def _bool_or_none(v):
        return v if isinstance(v, bool) else None

    separate = _bool_or_none(doc.get("separateCalFileForEachInput"))
    view: dict = {
        "separate_cal_per_input": separate,
        "input_c_weighted": _bool_or_none(doc.get("inputDeviceIsCWeighted")),
    }
    cal = doc.get("calDataAllInputs")
    if separate is not False:
        # Kalibrierung je Eingang (oder unbekannt): calDataAllInputs gilt nicht sicher, nicht
        # ausgewertet.
        view["cal_not_evaluated"] = True
    elif isinstance(cal, dict):
        view["cal_file_set"] = bool(cal.get("calFilePath"))
        for src, dst in (
            ("dBFSAt94dBSPL", "dbfs_at_94db_spl"),
            ("fullScaleSineVrms", "full_scale_sine_vrms"),
        ):
            v = cal.get(src)
            view[dst] = float(v) if is_finite_number(v) else None
    return view


def fetch_chain_settings(*, port: int = DEFAULT_PORT, opener=None) -> dict:
    """Momentaufnahme der aktuellen REW-Messketten-Einstellungen (nur GET, Whitelist)."""
    _check_port(port)
    opener = opener or _default_opener()
    docs = {k: load_json(_get_json(opener, port, path)) for k, path in SETTINGS_PATHS.items()}
    fs = docs["full_scale_vrms"]
    if not (
        isinstance(fs, dict)
        and is_finite_number(fs.get("value"))
        and fs["value"] > 0
        and fs.get("unit") == "V"
    ):
        raise InvalidDataLayoutError("full-scale-vrms: value/unit ungültig")
    view: dict = {
        "input_polynomial": _polynomial_view(docs["input_polynomial"]),
        "output_polynomial": _polynomial_view(docs["output_polynomial"]),
        "generator_full_scale_vrms": float(fs["value"]),
        "input_cal": _input_cal_view(docs["input_cal"]),
    }
    flags = [SETTINGS_AT_QUERY_TIME]
    if not all(
        v["neutral"] for k in ("input_polynomial", "output_polynomial") for v in view[k].values()
    ):
        flags.append(POLYNOMIAL_ACTIVE)
    view["flags"] = flags
    return view


_FORBIDDEN_OUT_PARTS = frozenset({"fixtures"})


def _utc_now() -> str:
    """Abfragezeit in UTC (ISO 8601, Sekunden). Belegt die Abfrage, nicht den Messzeitpunkt."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def main(argv: list[str] | None = None) -> int:
    """Kommandozeile: ``--uuid`` (mehrfach) und/oder ``--settings``; nur GET auf 127.0.0.1."""
    import argparse
    import os
    import sys

    from .exceptions import RewDistortionError
    from .sources.rew_api import fetch_measurement

    parser = argparse.ArgumentParser(
        prog="python -m rew_distortion.live_check",
        description=(
            "Live-Zusatzprüfungen: dBr-Gegenprobe und Momentaufnahme der Messkette (nur "
            "GET)."
        ),
    )
    parser.add_argument("--uuid", action="append", default=[], help="UUID einer Messung (mehrfach)")
    parser.add_argument(
        "--settings", action="store_true", help="Messketten-Einstellungen mit ausgeben"
    )
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--tolerance-db", type=float, default=DEFAULT_DBR_TOLERANCE_DB)
    parser.add_argument("--out", required=True, help="Ausgabeverzeichnis (nicht unter fixtures)")
    args = parser.parse_args(argv)

    if not args.uuid and not args.settings:
        print("Fehler: NOTHING_TO_DO", file=sys.stderr)
        return 2
    if not all(_UUID.fullmatch(u) for u in args.uuid):
        print("Fehler: UUID_FORMAT", file=sys.stderr)
        return 2
    if not 1 <= args.port <= 65535:
        print("Fehler: PORT_RANGE", file=sys.stderr)
        return 2
    if not (math.isfinite(args.tolerance_db) and args.tolerance_db > 0):
        print("Fehler: THRESHOLD_RANGE", file=sys.stderr)
        return 2
    parts = set(os.path.normcase(os.path.realpath(args.out)).split(os.sep))
    if parts & _FORBIDDEN_OUT_PARTS:
        print("Fehler: Ausgabe unter fixtures ist nicht zulässig", file=sys.stderr)
        return 2

    report: dict = {"query_started_utc": _utc_now(), "measurements": []}
    try:
        for u in args.uuid:
            curve = fetch_measurement(u, port=args.port)
            check = dbr_crosscheck(
                curve, fetch_dbr(u, port=args.port), tolerance_db=args.tolerance_db
            )
            check["identity"] = durable_identity(curve)
            check["title"] = curve.ref.title
            check["rew_version"] = curve.source.rew_version
            report["measurements"].append(check)
        if args.settings:
            report["settings"] = fetch_chain_settings(port=args.port)
            # Verknüpfung (§14.2): dieselbe Abfrage wie diese Messungen, nicht der Messzeitpunkt.
            report["settings"]["linked_uuids"] = list(args.uuid)
    except RewDistortionError as exc:
        print(f"Fehler: {exc.code}", file=sys.stderr)
        return 1
    except ValueError:
        print("Fehler: INVALID_VALUE", file=sys.stderr)
        return 1

    report["query_finished_utc"] = _utc_now()
    try:
        os.makedirs(args.out, exist_ok=True)
        path = os.path.join(args.out, "live_check.json")
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    except OSError:  # Meldung ohne Pfad
        print("Fehler: Ausgabe nicht schreibbar", file=sys.stderr)
        return 1
    for m in report["measurements"]:
        print(
            f"{m['title']}: {m['points_compared']}/{m['points_total']} verglichen, "
            f"THD-Abweichung {m['thd_dev_range_db']} dB, inkonsistent: {m['inconsistent_points']}"
        )
    if "settings" in report:
        print(f"Einstellungen (zum Abfragezeitpunkt): {', '.join(report['settings']['flags'])}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
