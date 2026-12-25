"""Stufe 4: Messketten-Prüfung aus Sweep-Distortion-Daten (Spezifikation §13).

Zwei Prüfungen, beide nur aus den dBFS-Werten der bestehenden Kurven (keine neuen REW-Abfragen):

1. ``eid_relative_db`` / ``fundamental_dip_points`` (FUNDAMENTAL_DIP_ARTIFACT):
   Der Fundamentalverlauf einer Sweep-Messung mit konstantem Stimuluspegel ist der
   Übertragungsweg H(f) bis zum Mikrofon (ABGELEITET; konstanter Pegel OFFEN, §13).
   Eine Harmonische n bei f wird über H(n·f) übertragen, die Grundwelle über H(f).
   Equivalent-Input-Bezug: ``Hn_dbfs(f) − fund_dbfs(n·f)``. Weicht der übliche Bezug
   ``Hn_dbfs(f) − fund_dbfs(f)`` davon um mindestens ``dip_threshold_db`` ab, ist der relative
   Klirr durch den Übertragungsweg (z. B. Raum-Dip bei f) verfälscht.

2. ``distance_test`` (MIC_DISTORTION_DOMINANT): zwei Messungen mit gleicher Ansteuerung,
   Mikrofon nah und fern. Je Frequenz und Harmonischer werden zwei Hypothesen verglichen:
   - Lautsprecher: ΔHn_rel = ΔH(n·f) − ΔH(f)
   - Mikrofon:     ΔHn_rel = (n − 1)·ΔH(f)
   mit ΔH(x) = fund_near(x) − fund_far(x) und ΔHn_rel = Änderung von Hn − fund(f).
   Liegen beide Vorhersagen näher als 2·R beieinander, ist die Messung nicht trennscharf.

Schwellen sind FESTLEGUNG (Arbeitswerte), die Physik ABGELEITET. Keine Aussage über die
absolute Messgenauigkeit (§1, §9 Nr. 20).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from .identity import durable_identity
from .models import DistortionCurve, DistortionPoint
from .quality.rules import NOISE_LIMITED, comparison_grid_flags

FUNDAMENTAL_DIP_ARTIFACT = "FUNDAMENTAL_DIP_ARTIFACT"
MIC_DISTORTION_DOMINANT = "MIC_DISTORTION_DOMINANT"
SPEAKER = "SPEAKER"
INCONCLUSIVE = "INCONCLUSIVE"
NOT_DISTINGUISHABLE = "NOT_DISTINGUISHABLE"
NOISE_LIMITED_RESULT = "NOISE_LIMITED"
NO_HARMONIC = "NO_HARMONIC"
OUTSIDE_RANGE = "OUTSIDE_RANGE"

# FESTLEGUNG (Arbeitswerte, §13): Wiederholbarkeit R und Dip-Schwelle.
DEFAULT_REPEATABILITY_DB = 1.0
DEFAULT_DIP_THRESHOLD_DB = 6.0
# FESTLEGUNG: geprüfte Harmonische (H2, H3); höhere liegen oft unter dem Rauschen.
DEFAULT_HARMONICS = (2, 3)
# FESTLEGUNG (Review 30.11.2026): Gesamturteil nur aus Punkten, deren n·f exakt auf dem Raster liegt
# (H3 bei ppo = 3 nie: interpoliert, schmale Dips unsichtbar), mit Mindestanzahl und Mindestanteil.
MIN_VERDICT_POINTS = 3
MIN_MIC_SHARE = 0.2
MIN_SPEAKER_SHARE = 0.8
_GRID_REL_TOL = 1e-9


def fund_at(points: Sequence[DistortionPoint], freq_hz: float) -> float | None:
    """Fundamentalpegel (dBFS) bei ``freq_hz``, linear in log(f) zwischen Rasterpunkten.

    Interpolation ist ABGELEITET (Raster ppo = 3, §9 Nr. 18 OFFEN). Außerhalb des Rasters: None.
    """
    freqs = [p.freq_hz for p in points]
    if any(b <= a for a, b in zip(freqs, freqs[1:], strict=False)):
        raise ValueError("Frequenzen nicht streng steigend")
    if not freqs or freq_hz < freqs[0] or freq_hz > freqs[-1]:
        return None
    for i, f in enumerate(freqs):
        if f == freq_hz:
            return points[i].fund_dbfs
        if f > freq_hz:
            f0, f1 = freqs[i - 1], f
            y0, y1 = points[i - 1].fund_dbfs, points[i].fund_dbfs
            w = (math.log(freq_hz) - math.log(f0)) / (math.log(f1) - math.log(f0))
            return y0 + w * (y1 - y0)
    return None


def on_grid(points: Sequence[DistortionPoint], freq_hz: float) -> bool:
    """True, wenn ``freq_hz`` (bis auf Rundung) ein Rasterpunkt ist, also ohne Interpolation."""
    return any(abs(p.freq_hz - freq_hz) <= _GRID_REL_TOL * freq_hz for p in points)


def eid_relative_db(curve: DistortionCurve, point: DistortionPoint, n: int) -> float | None:
    """Hn bezogen auf den Übertragungsweg bei n·f: ``Hn_dbfs(f) − fund_dbfs(n·f)`` (dB)."""
    h = point.harmonics_dbfs.get(n)
    if h is None:
        return None
    ref = fund_at(curve.points, n * point.freq_hz)
    return None if ref is None else h - ref


def fundamental_dip_points(
    curve: DistortionCurve,
    harmonics: Sequence[int] = DEFAULT_HARMONICS,
    dip_threshold_db: float = DEFAULT_DIP_THRESHOLD_DB,
) -> list[dict]:
    """Punkte, deren relativer Klirr um ≥ Schwelle vom EID-Bezug abweicht (Hinweis, kein
    Ausschluss).
    """
    out = []
    for p in curve.points:
        for n in harmonics:
            eid = eid_relative_db(curve, p, n)
            h = p.harmonics_dbfs.get(n)
            if eid is None or h is None:
                continue
            raw_rel = h - p.fund_dbfs
            inflation = raw_rel - eid  # = fund(n·f) − fund(f)
            if abs(inflation) >= dip_threshold_db:
                out.append({
                    "freq_hz": p.freq_hz,
                    "harmonic": n,
                    "relative_db": round(raw_rel, 3),
                    "eid_relative_db": round(eid, 3),
                    "transfer_difference_db": round(inflation, 3),
                    "flag": FUNDAMENTAL_DIP_ARTIFACT,
                })
    return out


@dataclass(frozen=True)
class DistanceResult:
    freq_hz: float
    harmonic: int
    delta_level_db: float | None
    delta_rel_db: float | None
    predicted_speaker_db: float | None
    predicted_mic_db: float | None
    verdict: str
    interpolated: bool = False

    def to_dict(self) -> dict:
        r = lambda v: None if v is None else round(v, 3)  # noqa: E731
        return {
            "freq_hz": self.freq_hz,
            "harmonic": self.harmonic,
            "delta_level_db": r(self.delta_level_db),
            "delta_rel_db": r(self.delta_rel_db),
            "predicted_speaker_db": r(self.predicted_speaker_db),
            "predicted_mic_db": r(self.predicted_mic_db),
            "verdict": self.verdict,
            "interpolated": self.interpolated,
        }


def _harmonic_noise_limited(p: DistortionPoint, n: int) -> bool:
    return NOISE_LIMITED in p.quality_flags or p.harmonics_dbfs[n] <= p.noise_dbfs


def distance_test(
    near: DistortionCurve,
    far: DistortionCurve,
    harmonics: Sequence[int] = DEFAULT_HARMONICS,
    repeatability_db: float = DEFAULT_REPEATABILITY_DB,
    band_hz: tuple[float, float] | None = None,
) -> list[DistanceResult]:
    """Abstandstest je gemeinsamer Frequenz (exakt gleiche Frequenzen) und Harmonischer."""
    if not math.isfinite(repeatability_db) or repeatability_db <= 0:
        raise ValueError("repeatability_db muss endlich und > 0 sein")
    far_by_f = {p.freq_hz: p for p in far.points}
    results: list[DistanceResult] = []
    for pn in near.points:
        pf = far_by_f.get(pn.freq_hz)
        if pf is None:
            continue
        f = pn.freq_hz
        if band_hz is not None and not (band_hz[0] <= f <= band_hz[1]):
            continue
        d_level = pn.fund_dbfs - pf.fund_dbfs
        for n in harmonics:
            if n not in pn.harmonics_dbfs or n not in pf.harmonics_dbfs:
                results.append(DistanceResult(f, n, d_level, None, None, None, NO_HARMONIC))
                continue
            if band_hz is not None and n * f > band_hz[1]:
                # Harmonische ausserhalb des Bands: anderer Treiber moeglich (Spezifikation §13).
                results.append(DistanceResult(f, n, d_level, None, None, None, OUTSIDE_RANGE))
                continue
            if _harmonic_noise_limited(pn, n) or _harmonic_noise_limited(pf, n):
                results.append(
                    DistanceResult(f, n, d_level, None, None, None, NOISE_LIMITED_RESULT)
                )
                continue
            near_nf = fund_at(near.points, n * f)
            far_nf = fund_at(far.points, n * f)
            d_rel = (pn.harmonics_dbfs[n] - pn.fund_dbfs) - (pf.harmonics_dbfs[n] - pf.fund_dbfs)
            if near_nf is None or far_nf is None:
                results.append(DistanceResult(f, n, d_level, d_rel, None, None, OUTSIDE_RANGE))
                continue
            interpolated = not (on_grid(near.points, n * f) and on_grid(far.points, n * f))
            pred_spk = (near_nf - far_nf) - d_level
            pred_mic = (n - 1) * d_level
            r = repeatability_db
            if abs(pred_spk - pred_mic) <= 2 * r:
                verdict = NOT_DISTINGUISHABLE
            elif abs(d_rel - pred_spk) <= r:
                verdict = SPEAKER
            elif abs(d_rel - pred_mic) <= r:
                verdict = MIC_DISTORTION_DOMINANT
            else:
                verdict = INCONCLUSIVE
            results.append(
                DistanceResult(f, n, d_level, d_rel, pred_spk, pred_mic, verdict, interpolated)
            )
    return results


def summarize(results: Sequence[DistanceResult]) -> dict:
    """Zählung je Harmonischer und Gesamturteil (FESTLEGUNG, Spezifikation §13).

    Gewertet werden nur nicht interpolierte Punkte mit SPEAKER, MIC_DISTORTION_DOMINANT oder
    INCONCLUSIVE. MIC_DISTORTION_DOMINANT ab ``MIN_VERDICT_POINTS`` Punkten und
    ``MIN_MIC_SHARE`` Anteil (konservativ für die Lautsprecheraussage); SPEAKER ab
    ``MIN_VERDICT_POINTS`` Punkten und ``MIN_SPEAKER_SHARE`` Anteil; sonst INCONCLUSIVE.
    """
    by_n: dict[str, dict[str, int]] = {}
    for res in results:
        key = f"H{res.harmonic}" + (" (interpoliert)" if res.interpolated else "")
        counts = by_n.setdefault(key, {})
        counts[res.verdict] = counts.get(res.verdict, 0) + 1
    judged = [
        r.verdict
        for r in results
        if not r.interpolated and r.verdict in (SPEAKER, MIC_DISTORTION_DOMINANT, INCONCLUSIVE)
    ]
    n_mic = judged.count(MIC_DISTORTION_DOMINANT)
    n_spk = judged.count(SPEAKER)
    if n_mic >= MIN_VERDICT_POINTS and n_mic >= MIN_MIC_SHARE * len(judged):
        overall = MIC_DISTORTION_DOMINANT
    elif n_spk >= MIN_VERDICT_POINTS and n_spk >= MIN_SPEAKER_SHARE * len(judged):
        overall = SPEAKER
    else:
        overall = INCONCLUSIVE
    return {
        "counts": by_n,
        "overall": overall,
        "n_judged": len(judged),
        "n_mic": n_mic,
        "n_speaker": n_spk,
    }


def build_chain_report(
    near: DistortionCurve,
    far: DistortionCurve,
    *,
    repeatability_db: float = DEFAULT_REPEATABILITY_DB,
    dip_threshold_db: float = DEFAULT_DIP_THRESHOLD_DB,
    band_hz: tuple[float, float] | None = None,
) -> dict:
    results = distance_test(near, far, repeatability_db=repeatability_db, band_hz=band_hz)
    common = {p.freq_hz for p in near.points} & {p.freq_hz for p in far.points}
    return {
        "n_common_freqs": len(common),
        "n_near_only": len(near.points) - len(common),
        "n_far_only": len(far.points) - len(common),
        "near_uuid": near.ref.uuid,
        "far_uuid": far.ref.uuid,
        "near_identity": durable_identity(near, public=True),
        "far_identity": durable_identity(far, public=True),
        "near_measurement_flags": list(near.quality_flags),
        "far_measurement_flags": list(far.quality_flags),
        "comparison_flags": list(comparison_grid_flags(near, far)),
        "repeatability_db": repeatability_db,
        "dip_threshold_db": dip_threshold_db,
        "band_hz": list(band_hz) if band_hz else None,
        "hinweis": (
            "Schwellen sind Arbeitswerte (FESTLEGUNG). Auswertung nur gültig, wo ein Treiber "
            "Grundwelle und Harmonische abstrahlt und die Ansteuerung beider Messungen gleich war "
            "(Spezifikation §13). SPEAKER umfasst Lautsprecher, Verstärker und DAC (alles vor dem "
            "Übertragungsweg). FUNDAMENTAL_DIP_ARTIFACT markiert jede Übertragungsdifferenz, auch "
            "Filterflanken einer aktiven Weiche oder eines DSP. Keine Aussage über absolute "
            "Messgenauigkeit (§1)."
        ),
        "distance_test": {
            "summary": summarize(results),
            "points": [r.to_dict() for r in results],
        },
        "fundamental_dip": {
            "near": fundamental_dip_points(near, dip_threshold_db=dip_threshold_db),
            "far": fundamental_dip_points(far, dip_threshold_db=dip_threshold_db),
        },
    }


def to_markdown(report: dict) -> str:
    s = report["distance_test"]["summary"]
    lines = [
        "# Messketten-Prüfung (Abstandstest)",
        "",
        report["hinweis"],
        "",
        f"Nah: `{report['near_uuid']}` · Fern: `{report['far_uuid']}` · R = "
        f"{report['repeatability_db']} dB",
        "",
        f"Daten-SHA-256 nah `{report['near_identity']['daten_sha256'][:16]}…` · fern "
        f"`{report['far_identity']['daten_sha256'][:16]}…` (UUIDs sind Sitzungsschlüssel)",
        "",
        f"Gemeinsame Frequenzen: {report['n_common_freqs']} (nur nah: {report['n_near_only']}, "
        f"nur fern: {report['n_far_only']})",
        "",
        f"Hinweise nah: {', '.join(report['near_measurement_flags']) or 'keine'} · fern: "
        f"{', '.join(report['far_measurement_flags']) or 'keine'} · zum Vergleich: "
        f"{', '.join(report['comparison_flags']) or 'keine'}",
        "",
        f"**Gesamturteil: {s['overall']}** (gewertet: {s['n_judged']}, SPEAKER: {s['n_speaker']}, "
        f"MIC: {s['n_mic']}; interpolierte Punkte zählen nicht)",
        "",
        "| Harmonische | Urteile |",
        "|---|---|",
    ]
    for n, counts in sorted(s["counts"].items()):
        lines.append(f"| {n} | {', '.join(f'{k}: {v}' for k, v in sorted(counts.items()))} |")
    for side in ("near", "far"):
        dips = report["fundamental_dip"][side]
        freqs = sorted({d["freq_hz"] for d in dips})
        lines.append("")
        lines.append(
            f"FUNDAMENTAL_DIP_ARTIFACT ({side}): {', '.join(f'{f:g}' for f in freqs) or 'keine'} Hz"
        )
    lines.append("")
    return "\n".join(lines)


_FORBIDDEN_OUT_PARTS = frozenset({"fixtures"})


def main(argv: list[str] | None = None) -> int:
    """Kommandozeile: ``--near``/``--far`` (Verzeichnisse) oder ``--near-uuid``/``--far-uuid``
    (nur GET).
    """
    import argparse
    import json
    import os
    import sys

    from .exceptions import RewDistortionError
    from .multi import analyze_for_comparison
    from .parsers.measurements import _UUID
    from .sources.file_loader import load_file_curve
    from .sources.rew_api import DEFAULT_PORT, fetch_measurement

    parser = argparse.ArgumentParser(
        prog="python -m rew_distortion.chain_check",
        description=(
            "Messketten-Prüfung: Abstandstest (nah/fern) und Raum-Dip-Hinweis (Spezifikation "
            "§13)."
        ),
    )
    parser.add_argument("--near", help="Messungsverzeichnis, Mikrofon nah (Dateiquelle)")
    parser.add_argument("--far", help="Messungsverzeichnis, Mikrofon fern (Dateiquelle)")
    parser.add_argument("--near-uuid", help="UUID, Mikrofon nah (UUID-Modus)")
    parser.add_argument("--far-uuid", help="UUID, Mikrofon fern (UUID-Modus)")
    parser.add_argument(
        "--port", type=int, default=None, help="Port der lokalen REW-API (nur UUID-Modus)"
    )
    parser.add_argument("--repeatability-db", type=float, default=DEFAULT_REPEATABILITY_DB)
    parser.add_argument("--dip-threshold-db", type=float, default=DEFAULT_DIP_THRESHOLD_DB)
    parser.add_argument("--band", type=float, nargs=2, metavar=("F_MIN", "F_MAX"), default=None)
    parser.add_argument("--out", required=True, help="Ausgabeverzeichnis (nicht unter fixtures)")
    args = parser.parse_args(argv)

    uuid_mode = args.near_uuid is not None or args.far_uuid is not None
    file_mode = args.near is not None or args.far is not None
    if uuid_mode and file_mode:
        print("Fehler: MODE_MIXED", file=sys.stderr)
        return 2
    if uuid_mode and (args.near_uuid is None or args.far_uuid is None):
        print("Fehler: MODE_INCOMPLETE", file=sys.stderr)
        return 2
    if not uuid_mode and (args.near is None or args.far is None):
        print("Fehler: MODE_INCOMPLETE", file=sys.stderr)
        return 2
    if not uuid_mode and args.port is not None:
        print("Fehler: MODE_MIXED", file=sys.stderr)
        return 2
    port = DEFAULT_PORT if args.port is None else args.port
    if uuid_mode:
        if not all(_UUID.fullmatch(u) for u in (args.near_uuid, args.far_uuid)):
            print("Fehler: UUID_FORMAT", file=sys.stderr)
            return 2
        if args.near_uuid.lower() == args.far_uuid.lower():
            print("Fehler: SAME_MEASUREMENT", file=sys.stderr)
            return 2
        if not 1 <= port <= 65535:
            print("Fehler: PORT_RANGE", file=sys.stderr)
            return 2
    if not (
        math.isfinite(args.repeatability_db)
        and args.repeatability_db > 0
        and math.isfinite(args.dip_threshold_db)
        and args.dip_threshold_db > 0
    ):
        print("Fehler: THRESHOLD_RANGE", file=sys.stderr)
        return 2
    band = tuple(args.band) if args.band else None
    if band is not None and not (
        math.isfinite(band[0]) and math.isfinite(band[1]) and 0 < band[0] < band[1]
    ):
        print("Fehler: BAND_RANGE", file=sys.stderr)
        return 2
    parts = set(os.path.normcase(os.path.realpath(args.out)).split(os.sep))
    if parts & _FORBIDDEN_OUT_PARTS:
        print("Fehler: Ausgabe unter fixtures ist nicht zulässig", file=sys.stderr)
        return 2

    try:
        if uuid_mode:
            sources = [fetch_measurement(u, port=port) for u in (args.near_uuid, args.far_uuid)]
        else:
            sources = [load_file_curve(d) for d in (args.near, args.far)]
        near, far = (analyze_for_comparison(c) for c in sources)
    except RewDistortionError as exc:
        print(f"Fehler: {exc.code}", file=sys.stderr)
        return 1
    if near.ref.uuid == far.ref.uuid:
        print("Fehler: SAME_MEASUREMENT", file=sys.stderr)
        return 2

    try:
        report = build_chain_report(
            near,
            far,
            repeatability_db=args.repeatability_db,
            dip_threshold_db=args.dip_threshold_db,
            band_hz=band,
        )
    except ValueError:  # z. B. nicht streng steigende Frequenzen; Meldung ohne Pfad
        print("Fehler: INVALID_VALUE", file=sys.stderr)
        return 1
    try:
        os.makedirs(args.out, exist_ok=True)
        with open(os.path.join(args.out, "messkette.json"), "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2, sort_keys=True)
            fh.write("\n")
        with open(os.path.join(args.out, "messkette.md"), "w", encoding="utf-8") as fh:
            fh.write(to_markdown(report))
    except OSError:
        print("Fehler: Ausgabe nicht schreibbar", file=sys.stderr)
        return 1
    print(
        "geschrieben: messkette.json, messkette.md · Gesamturteil "
        f"{report['distance_test']['summary']['overall']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
