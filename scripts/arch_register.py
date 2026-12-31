"""Rebuild the offline diagnostic register from pinned rows and the draft solver.

Run as python -m scripts.arch_register with both source packages installed.
No interpolated area is returned to either runtime package.
"""

from __future__ import annotations

import argparse
import csv
import io
import math
from collections.abc import Iterator

import numpy as np
from culvert_solver import InvalidInputError, TabulatedGeometry
from scipy.interpolate import CubicSpline, PchipInterpolator

from run_hy8 import ShapeDBProfile, extract_shapedb_profiles
from run_hy8.shapedb_profiles import PROFILE_SCREEN_LIMIT
from scripts.arch_circles import circle_area_m2
from scripts.audit_shapedb_profiles import residual_pct, tangent_row
from scripts.check_arch_sections import FAMILIES
from scripts.compare_native_arch_cases import CASES, CATALOGUE

REGISTER = CATALOGUE.with_name("arch_register.csv")
NATIVE = {(case.table_path, case.row): case.case_id for case in CASES}
PointList = tuple[tuple[float, float], ...]


def boundary_integral(points: PointList, method: type[CubicSpline] | type[PchipInterpolator]) -> tuple[float, bool]:
    """Return signed integral of y dx and whether x reverses along a cubic segment."""
    xy = np.asarray(points, dtype=float)
    chord = np.linalg.norm(np.diff(xy, axis=0), axis=1)
    if np.any(chord <= 0):
        msg = "Repeated boundary point"
        raise ValueError(msg)
    t = np.r_[0.0, np.cumsum(chord)]
    curve = method(t, xy)
    # y(t) x'(t) is at most quintic. Three-point Gauss-Legendre is exact
    # on each interval apart from floating-point roundoff.
    nodes = np.array([-math.sqrt(0.6), 0, math.sqrt(0.6)])
    locations = t[:-1, None] + chord[:, None] * (nodes + 1) / 2
    integral = (curve(locations)[:, :, 1] * curve(locations, 1)[:, :, 0]) @ np.array([5, 8, 5])
    # Check the entire quadratic dx/dt, including the interior minimum.
    a, b, c = curve.c[:3, :, 0]
    local = np.clip(np.divide(-b, 3 * a, out=np.zeros_like(a), where=a > 0), 0, chord)
    dx = np.minimum(curve(t, 1)[:-1, 0], curve(t, 1)[1:, 0])
    reversed_x = bool(np.any(np.minimum(dx, (3 * a * local + 2 * b) * local + c) < -1e-10))
    return float(integral @ chord / 18), reversed_x


def _screen(row: ShapeDBProfile) -> str:
    if row.closed_shell:
        return "pipe_arch"
    if not row.geometry_usable:
        return "excluded_source"
    try:
        TabulatedGeometry.from_envelopes(row.upper_m, row.lower_m, shape=FAMILIES[row.family], source=row.table_path)
    except InvalidInputError:
        return "excluded_wall"
    if not row.reconciliation_flags:
        return "within_screen"
    area = "linear_area_discrepancy" in row.reconciliation_flags
    dimension = any(flag in row.reconciliation_flags for flag in ("span_discrepancy", "rise_discrepancy"))
    if area and dimension:
        return "dimension_and_area"
    return "area_only" if area else "dimension_only"


def _curves(row: ShapeDBProfile) -> dict[str, object]:
    data: dict[str, object] = {}
    for name, method in (("pchip", PchipInterpolator), ("cubic", CubicSpline)):
        error, reverse = None, None
        if row.geometry_usable:
            top, backward_top = boundary_integral(row.upper_m, method)
            bed, backward_bed = boundary_integral(row.lower_m, method)
            error = residual_pct(top - bed, row.nominal_area_m2)
            reverse = backward_top or backward_bed
        data[f"{name}_area_pct"] = error
        data[f"{name}_reverses_x"] = reverse
    return data


def _format(value: object) -> str:
    if isinstance(value, float):
        if not math.isfinite(value):
            msg = "Nonfinite diagnostic value"
            raise ValueError(msg)
        return f"{value:.6f}" if abs(value) >= 0.0000005 else "0.000000"
    return "" if value is None else str(value)


def rows() -> Iterator[dict[str, str]]:
    """Keep every source row, geometry duplicate, exclusion and native case link."""
    groups: dict[tuple[PointList, PointList], int] = {}
    for row in extract_shapedb_profiles(CATALOGUE):
        section = (row.upper_m, row.lower_m)
        group = groups.setdefault(section, len(groups) + 1) if row.upper_m else None
        tangent = tangent_row(row) if row.closed_shell else {}
        circle = circle_area_m2(row) if row.family in {"High-Profile Arch", "Low-Profile Arch"} else None
        data = {
            "table_path": row.table_path,
            "row": row.row_index_zero_based,
            "profile_group": group,
            "classification": _screen(row),
            "source_flags": "|".join(row.geometry_flags),
            "nominal_flags": "|".join(row.reconciliation_flags),
            "span_pct": residual_pct(row.sampled_span_m, row.nominal_span_m),
            "rise_pct": residual_pct(row.sampled_rise_m, row.nominal_rise_m),
            "linear_area_pct": residual_pct(row.linear_area_m2, row.nominal_area_m2),
            **_curves(row),
            "circle_area_pct": residual_pct(circle, row.nominal_area_m2),
            "tangent_status": tangent.get("tangent_status"),
            "tangent_span_pct": tangent.get("tangent_span_error_pct"),
            "tangent_area_pct": tangent.get("tangent_area_error_pct"),
            "native_case": NATIVE.get((row.table_path, row.row_index_zero_based)),
        }
        yield {key: _format(value) for key, value in data.items()}


def main() -> None:
    """Write the complete register or check the committed copy."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    records = list(rows())
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=list(records[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    if args.check:
        if REGISTER.read_text(encoding="utf-8") != buffer.getvalue():
            parser.error("Register differs. Inspect the source, method and dependency versions.")
    else:
        REGISTER.write_text(buffer.getvalue(), encoding="utf-8", newline="")
    print(f"{len(records)} rows, {100 * PROFILE_SCREEN_LIMIT:g}% diagnostic threshold")


if __name__ == "__main__":
    main()
