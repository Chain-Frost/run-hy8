"""Check the two draft packages against independent vertical-strip integration.

Run with both source trees on PYTHONPATH. No HY-8 execution or implicit
selection of a design geometry is performed.
"""

from __future__ import annotations

import math
from collections import Counter
from itertools import pairwise
from pathlib import Path

from culvert_solver import (
    GRAVITATIONAL_ACCELERATION,
    GeometryShape,
    InvalidInputError,
    TabulatedGeometry,
    calculate_critical_depth,
    calculate_normal_depth,
)

from run_hy8 import ShapeDBProfile, extract_shapedb_profiles

FAMILIES = {
    "Arch, Open Bottom": GeometryShape.OPEN_BOTTOM_ARCH,
    "Concrete Open-Bottom Arch": GeometryShape.CONCRETE_OPEN_BOTTOM_ARCH,
    "High-Profile Arch": GeometryShape.HIGH_PROFILE_ARCH,
    "Low-Profile Arch": GeometryShape.LOW_PROFILE_ARCH,
    "Metal Box": GeometryShape.METAL_BOX,
}


def _integrals(points: tuple[tuple[float, float], ...], depth: float) -> tuple[float, float]:
    """Integrate positive water height and half its square along one boundary."""
    area = moment = 0.0
    for (x, y), (end, z) in pairwise(points):
        a, b = sorted((depth - y, depth - z))
        if b <= 0:
            continue
        dx = end - x
        if a < 0:
            dx *= b / (b - a)
            a = 0.0
        area += dx * (a + b) / 2
        moment += dx * (a * a + a * b + b * b) / 6
    return area, moment


def check_profile(row: ShapeDBProfile, section: TabulatedGeometry) -> None:
    """Compare two integrations and recover shallow free-surface depths."""
    for fraction in (0.1, 0.25, 0.5, 0.75, 0.9, 1.0):
        depth = section.rise * fraction
        floor, floor_moment = _integrals(row.lower_m, depth)
        roof, roof_moment = _integrals(row.upper_m, depth)
        for measured, expected in (
            (section.area(depth), floor - roof),
            (section.hydrostatic_pressure_moment(depth), floor_moment - roof_moment),
        ):
            if not math.isclose(measured, expected, abs_tol=1e-10, rel_tol=1e-10):
                msg = f"{section.source} at {depth} m: {measured} differs from {expected}"
                raise ArithmeticError(msg)
        if fraction <= 0.5:
            area = floor - roof
            critical_flow = math.sqrt(GRAVITATIONAL_ACCELERATION * area**3 / section.top_width(depth))
            normal_flow = area * (area / section.wetted_perimeter(depth)) ** (2 / 3)
            critical = calculate_critical_depth(section, critical_flow)
            normal = calculate_normal_depth(section, normal_flow, slope=0.0004, roughness=0.02)
            if max(abs(critical.depth - depth), abs(normal.depth - depth)) > 1e-6:
                msg = f"Depth round trip failed for {section.source} at {depth} m."
                raise ArithmeticError(msg)


def main() -> None:
    """Report excluded profiles separately from discrepancies in nominal data."""
    source = Path(__file__).resolve().parents[1] / "reference_docs/catalogue/shape_catalogue.json"
    counts: Counter[str] = Counter()
    for row in extract_shapedb_profiles(source):
        if row.closed_shell:
            continue
        identity = f"{row.table_path} row {row.row_index_zero_based}"
        if not row.geometry_usable:
            print(identity, row.geometry_flags)
            counts["source exclusions"] += 1
            continue
        try:
            section = TabulatedGeometry.from_envelopes(
                row.upper_m, row.lower_m, shape=FAMILIES[row.family], source=identity
            )
        except InvalidInputError as exc:
            print(identity, exc)
            counts["unsupported profile"] += 1
            continue
        check_profile(row, section)
        counts[row.family] += 1
        if row.reconciliation_flags:
            counts["checked with nominal discrepancies"] += 1
    print(dict(counts))
    if sum(counts[key] for key in FAMILIES) != 777:
        msg = "Profile coverage changed. Review the exclusions against the pinned ShapeDB evidence."
        raise ValueError(msg)


if __name__ == "__main__":
    main()
