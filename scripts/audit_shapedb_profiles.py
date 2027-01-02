"""Export candidate geometry and compare Pipe Arch rows with a local tangent solver."""

from __future__ import annotations

import argparse
import csv
import json
import math
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from run_hy8.shapedb_profiles import (
    PROFILE_SCREEN_LIMIT,
    SHAPEDB_EXPORT_SHA256,
    ShapeDBProfile,
    extract_shapedb_profiles,
)

if TYPE_CHECKING:
    from culvert_solver import PipeArchGeometry

ROOT = Path(__file__).resolve().parents[1]
INCH_M = 0.0254


def residual_pct(measured: float | None, nominal: float) -> float | None:
    """Return the signed difference as a percentage of the nominal value."""
    return None if measured is None else 100 * (measured / nominal - 1)


def profile_row(profile: ShapeDBProfile) -> dict[str, object]:
    """Record source identities, coordinates, metrics and screening results."""
    return {
        "family": profile.family,
        "material": profile.material,
        "table_path": profile.table_path,
        "geometry_path": profile.geometry_path,
        "row_index_zero_based": profile.row_index_zero_based,
        "point_count": len(profile.upper_m),
        "nominal_span_m": profile.nominal_span_m,
        "nominal_rise_m": profile.nominal_rise_m,
        "nominal_area_m2": profile.nominal_area_m2,
        "bottom_span_m": profile.bottom_span_m,
        "raw_dimensions": json.dumps(dict(profile.raw_dimensions)),
        "sampled_span_m": profile.sampled_span_m,
        "sampled_rise_m": profile.sampled_rise_m,
        "linear_area_m2": profile.linear_area_m2,
        "sampled_span_error_pct": residual_pct(profile.sampled_span_m, profile.nominal_span_m),
        "sampled_rise_error_pct": residual_pct(profile.sampled_rise_m, profile.nominal_rise_m),
        "linear_area_error_pct": residual_pct(profile.linear_area_m2, profile.nominal_area_m2),
        "geometry_flags": "|".join(profile.geometry_flags),
        "reconciliation_flags": "|".join(profile.reconciliation_flags),
        "upper_m": json.dumps(profile.upper_m, separators=(",", ":")),
        "lower_m": json.dumps(profile.lower_m, separators=(",", ":")),
    }


def radial_residual(profile: ShapeDBProfile, *, bottom: float, top: float, corner: float, side_height: float) -> float:
    """Return the largest distance of a source point to its nearest nominal circle."""
    midpoint = profile.nominal_span_m / 2
    corner_x = midpoint - corner
    crown_centre_y = profile.nominal_rise_m - top
    return max(
        min(
            abs(math.hypot(x - midpoint, y - bottom) - bottom),
            abs(math.hypot(x - midpoint, y - crown_centre_y) - top),
            abs(math.hypot(abs(x - midpoint) - corner_x, y - side_height) - corner),
        )
        for x, y in (*profile.upper_m, *profile.lower_m)
    )


def _tangent_width_residual(profile: ShapeDBProfile, geometry: PipeArchGeometry) -> float:
    # Compare each point to the tangent wall at its ordinate. Use the nominal
    # centreline on both profiles and clip float32 source rounding at the crown.
    midpoint = profile.nominal_span_m / 2
    return max(
        abs(abs(x - midpoint) - geometry.top_width(max(0.0, min(geometry.rise, y))) / 2)
        for x, y in (*profile.upper_m, *profile.lower_m)
    )


def tangent_row(profile: ShapeDBProfile) -> dict[str, object]:
    """Compare one native Pipe Arch row with the independent analytic geometry."""
    from culvert_solver import InvalidInputError, PipeArchGeometry  # noqa: PLC0415

    values = dict(profile.raw_dimensions)
    bottom, top, corner, side_height = (values[name] * INCH_M for name in ("Br", "Tr", "Cr", "B"))
    corner_x = profile.nominal_span_m / 2 - corner
    nominal_top = profile.nominal_rise_m - top
    # These are signed distance errors. Zero is the internal tangency condition.
    bottom_gap = math.hypot(corner_x, bottom - side_height) - (bottom - corner)
    top_gap = math.hypot(corner_x, side_height - nominal_top) - (top - corner)

    tangent_span = tangent_area = span_error = area_error = wall_residual = tangent_b = None
    reason = ""
    try:
        tangent = PipeArchGeometry(
            rise=profile.nominal_rise_m, bottom_radius=bottom, top_radius=top, corner_radius=corner
        )
    except InvalidInputError as error:
        status = "outside_tangent_domain"
        reason = str(error)
    else:
        tangent_span = tangent.span
        tangent_area = tangent.area_full
        span_error = residual_pct(tangent_span, profile.nominal_span_m)
        area_error = residual_pct(tangent_area, profile.nominal_area_m2)
        wall_residual = _tangent_width_residual(profile, tangent)
        separation = bottom + top - profile.nominal_rise_m
        tangent_b = bottom - (separation + (bottom - top) * (bottom + top - 2 * corner) / separation) / 2
        errors = tuple(
            name
            for name, error_pct in (("span", span_error), ("area", area_error))
            if error_pct is not None and abs(error_pct) > 100 * PROFILE_SCREEN_LIMIT
        )
        status = "_and_".join(errors) + "_discrepancy" if errors else "within_screen"

    sidepoint_y = (profile.upper_m[0][1], profile.upper_m[-1][1], profile.lower_m[0][1], profile.lower_m[-1][1])
    return {
        "material": profile.material,
        "table_path": profile.table_path,
        "row_index_zero_based": profile.row_index_zero_based,
        "span_in": values["Span"],
        "rise_in": values["Rise"],
        "area_ft2": values["Area"],
        "br_in": values["Br"],
        "tr_in": values["Tr"],
        "cr_in": values["Cr"],
        "b_in": values["B"],
        "tangent_status": status,
        "tangent_rejection": reason,
        "tangent_span_m": tangent_span,
        "tangent_span_error_pct": span_error,
        "tangent_area_m2": tangent_area,
        "tangent_area_error_pct": area_error,
        "tangent_b_m": tangent_b,
        "tangent_b_minus_source_b_m": None if tangent_b is None else tangent_b - side_height,
        "tangent_max_half_width_error_m": wall_residual,
        "sampled_span_error_pct": residual_pct(profile.sampled_span_m, profile.nominal_span_m),
        "linear_area_error_pct": residual_pct(profile.linear_area_m2, profile.nominal_area_m2),
        "source_b_max_endpoint_error_m": max(abs(y - side_height) for y in sidepoint_y),
        "source_nominal_circle_max_residual_m": radial_residual(
            profile, bottom=bottom, top=top, corner=corner, side_height=side_height
        ),
        "source_nominal_bottom_tangency_gap_m": bottom_gap,
        "source_nominal_top_tangency_gap_m": top_gap,
        "geometry_flags": "|".join(profile.geometry_flags),
    }


def _write_csv(path: Path, rows: Iterable[dict[str, object]]) -> None:
    iterator = iter(rows)
    first = next(iterator)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=tuple(first), lineterminator="\n")
        writer.writeheader()
        writer.writerow(first)
        writer.writerows(iterator)


def _solver_source(checkout: Path) -> str:
    source = checkout.resolve() / "src"
    if not (source / "culvert_solver" / "geometry" / "pipe_arch.py").is_file():
        msg = f"PipeArchGeometry source was not found in {source}."
        raise FileNotFoundError(msg)
    sys.path.insert(0, str(source))
    return subprocess.check_output(  # noqa: S603
        ["git", "-C", str(checkout), "rev-parse", "HEAD"],  # noqa: S607
        text=True,
    ).strip()


def main() -> None:
    """Write complete profiles and optionally compare the tangent implementation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "reference_docs/catalogue/shape_catalogue.json")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--ryan-culverts", type=Path, help="Local checkout providing PipeArchGeometry")
    args = parser.parse_args()

    profiles = extract_shapedb_profiles(args.source)
    audit = [] if args.ryan_culverts is None else _tangent_report(profiles, args.ryan_culverts)
    args.output.mkdir(parents=True, exist_ok=True)
    _write_csv(args.output / "profiles.csv", (profile_row(profile) for profile in profiles))
    print(f"{len(profiles)} profiles from ShapeDB export {SHAPEDB_EXPORT_SHA256}")
    if audit:
        exceptions = [row for row in audit if row["tangent_status"] != "within_screen"]
        _write_csv(args.output / "pipe_arch_tangent.csv", audit)
        _write_csv(args.output / "pipe_arch_exceptions.csv", exceptions)
        print(f"{len(exceptions)} tangent exceptions among {len(audit)} Pipe Arch rows.")


def _tangent_report(profiles: tuple[ShapeDBProfile, ...], checkout: Path) -> list[dict[str, object]]:
    commit = _solver_source(checkout)
    return [
        {**tangent_row(profile), "tangent_solver_commit": commit}
        for profile in profiles
        if profile.family == "Pipe Arch"
    ]


if __name__ == "__main__":
    main()
