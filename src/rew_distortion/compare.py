"""Vergleich zwischen Messungen (Spezifikation 1.3, §5.3, §6, §6.1).

Vergleichseingrenzung: nur gemeinsame Frequenzen (exakte Gleichheit der geparsten Werte, §4 Regel
4).
Am gemeinsamen Punkt werden THD und Profil auf S∩ neu berechnet (§5.3). Einzelwerte bleiben
unverändert.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from .models import DistortionCurve, DistortionPoint
from .quality.rules import (
    DUPLICATE_TITLE,
    NOISE_LIMITED,
    comparison_grid_flags,
    harmonic_set_mismatch_at,
)
from .validation.consistency import HARMONIC_SET_MISMATCH, ProfileComparison, compare_profiles


@dataclass(frozen=True)
class PointComparison:
    """Vergleich an einer gemeinsamen Frequenz. Die vollständigen Punkte beider Seiten bleiben
    erhalten.
    """

    freq_hz: float
    first: DistortionPoint
    second: DistortionPoint
    profile: ProfileComparison | None


@dataclass(frozen=True)
class CurveComparison:
    """Ergebnis eines Vergleichs zweier Kurven (§6.1: je Vergleich).

    ``share_noise_limited`` ist None, wenn keine gemeinsame Frequenz existiert (N5: kein
    Ersatzwert).
    ``noise_threshold_db`` ist die gemeinsame Schwelle, sonst None.
    """

    first_uuid: str
    second_uuid: str
    common_freqs: tuple[float, ...]
    flags: tuple[str, ...]
    n_noise_limited: int
    share_noise_limited: float | None
    noise_threshold_db: float | None
    first_noise_threshold_db: float | None
    second_noise_threshold_db: float | None
    points: tuple[PointComparison, ...]


def compare_curves(first: DistortionCurve, second: DistortionCurve) -> CurveComparison:
    """Vergleicht zwei analysierte Kurven auf gemeinsamen Frequenzen."""
    flags = list(comparison_grid_flags(first, second))

    def add(flag: str) -> None:
        if flag not in flags:
            flags.append(flag)

    second_by_freq = {p.freq_hz: p for p in second.points}
    pairs = [(p, second_by_freq[p.freq_hz]) for p in first.points if p.freq_hz in second_by_freq]

    points: list[PointComparison] = []
    n_noise = 0
    for a, b in pairs:
        if harmonic_set_mismatch_at(a, b):
            add(HARMONIC_SET_MISMATCH)
        cmp = None
        if a.profile is not None and b.profile is not None:
            cmp = compare_profiles(a.profile, b.profile)
            for f in cmp.flags:
                add(f)
        points.append(PointComparison(a.freq_hz, a, b, cmp))
        if NOISE_LIMITED in a.quality_flags or NOISE_LIMITED in b.quality_flags:
            n_noise += 1

    share = round(100 * n_noise / len(pairs), 1) if pairs else None
    threshold = (
        first.noise_threshold_db if first.noise_threshold_db == second.noise_threshold_db else None
    )
    return CurveComparison(
        first_uuid=first.uuid,
        second_uuid=second.uuid,
        common_freqs=tuple(a.freq_hz for a, _ in pairs),
        flags=tuple(flags),
        n_noise_limited=n_noise,
        share_noise_limited=share,
        noise_threshold_db=threshold,
        first_noise_threshold_db=first.noise_threshold_db,
        second_noise_threshold_db=second.noise_threshold_db,
        points=tuple(points),
    )


def apply_set_flags(curves: tuple[DistortionCurve, ...]) -> tuple[DistortionCurve, ...]:
    """Setzt DUPLICATE_TITLE auf alle Kurven, deren Titel mehrfach vorkommt. UUID entscheidet
    (§6).
    """
    counts: dict[str, int] = {}
    for c in curves:
        counts[c.ref.title] = counts.get(c.ref.title, 0) + 1
    out = []
    for c in curves:
        if counts[c.ref.title] > 1 and DUPLICATE_TITLE not in c.quality_flags:
            out.append(replace(c, quality_flags=c.quality_flags + (DUPLICATE_TITLE,)))
        else:
            out.append(c)
    return tuple(out)


_FORBIDDEN_OUT_PARTS = frozenset({"fixtures"})


def main(argv: list[str] | None = None) -> int:
    """Kommandozeile (Stufen 3a und 3b): Referenz gegen weitere Messungen vergleichen.

    Dateiquelle: ``--reference DIR`` und weitere Verzeichnisse. UUID-Modus (Stufe 3b):
    ``--reference-uuid``
    und ``--uuid`` über die lokale REW-API, nur GET. Beide Quellen dürfen nicht gemischt werden.
    Ausgabe als ``vergleich.json`` und ``vergleich.md``. Ausgabeverzeichnisse unterhalb von
    ``fixtures``
    werden abgelehnt. Scheitert ein Abruf, endet der Lauf ohne Ausgabe.
    """
    import argparse
    import json
    import os
    import sys

    from .exceptions import RewDistortionError
    from .multi import analyze_for_comparison, build_report, to_markdown
    from .sources.file_loader import load_file_curve
    from .parsers.measurements import _UUID
    from .sources.rew_api import DEFAULT_PORT, fetch_measurement

    parser = argparse.ArgumentParser(
        prog="python -m rew_distortion.compare",
        description=(
            "Vergleicht Messungen mit einer Referenz: Dateiquelle oder UUID-Modus (lokale "
            "REW-API, nur GET)."
        ),
    )
    parser.add_argument("--reference", help="Messungsverzeichnis der Referenz (Dateiquelle)")
    parser.add_argument("--reference-uuid", help="UUID der Referenz (UUID-Modus)")
    parser.add_argument(
        "--uuid", action="append", default=[], help="weitere UUID (UUID-Modus, mehrfach)"
    )
    parser.add_argument(
        "--port", type=int, default=None, help="Port der lokalen REW-API (nur UUID-Modus)"
    )
    parser.add_argument("--out", required=True, help="Ausgabeverzeichnis (nicht unter fixtures)")
    parser.add_argument("dirs", nargs="*", help="weitere Messungsverzeichnisse (Dateiquelle)")
    args = parser.parse_args(argv)

    # Eingabefehler (Modus, Format, Port) ergeben Rückgabe 2, bevor eine Anfrage oder Ausgabe
    # entsteht.
    uuid_mode = args.reference_uuid is not None or bool(args.uuid)
    file_mode = args.reference is not None or bool(args.dirs)
    if uuid_mode and file_mode:
        print("Fehler: MODE_MIXED", file=sys.stderr)
        return 2
    if uuid_mode and (args.reference_uuid is None or not args.uuid):
        print("Fehler: MODE_INCOMPLETE", file=sys.stderr)
        return 2
    if not uuid_mode and (args.reference is None or not args.dirs):
        print("Fehler: MODE_INCOMPLETE", file=sys.stderr)
        return 2
    if not uuid_mode and args.port is not None:
        print("Fehler: MODE_MIXED", file=sys.stderr)
        return 2
    port = DEFAULT_PORT if args.port is None else args.port
    if uuid_mode:
        if not all(_UUID.fullmatch(u) for u in [args.reference_uuid, *args.uuid]):
            print("Fehler: UUID_FORMAT", file=sys.stderr)
            return 2
        if isinstance(port, bool) or not 1 <= port <= 65535:
            print("Fehler: PORT_RANGE", file=sys.stderr)
            return 2

    parts = set(os.path.normcase(os.path.realpath(args.out)).split(os.sep))
    if parts & _FORBIDDEN_OUT_PARTS:
        print("Fehler: Ausgabe unter fixtures ist nicht zulässig", file=sys.stderr)
        return 2

    try:
        if uuid_mode:
            sources = [fetch_measurement(u, port=port) for u in [args.reference_uuid, *args.uuid]]
        else:
            sources = [load_file_curve(d) for d in [args.reference, *args.dirs]]
        curves = apply_set_flags(tuple(analyze_for_comparison(c) for c in sources))
    except RewDistortionError as exc:
        print(f"Fehler: {exc.code}", file=sys.stderr)
        return 1

    report = build_report(curves[0], curves[1:])
    try:
        os.makedirs(args.out, exist_ok=True)
        with open(os.path.join(args.out, "vergleich.json"), "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2, sort_keys=True)
            fh.write("\n")
        with open(os.path.join(args.out, "vergleich.md"), "w", encoding="utf-8") as fh:
            fh.write(to_markdown(report))
    except OSError:  # Meldung ohne Pfad
        print("Fehler: Ausgabe nicht schreibbar", file=sys.stderr)
        return 1
    print("geschrieben: vergleich.json, vergleich.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
