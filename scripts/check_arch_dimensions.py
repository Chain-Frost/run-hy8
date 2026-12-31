"""Reproduce the pinned ShapeDB measurements in the arch dimension evidence."""

from __future__ import annotations

import math
from itertools import pairwise
from pathlib import Path

from run_hy8 import ShapeDBProfile, extract_shapedb_profiles

FOOT_M = 0.3048
INCH_M = 0.0254


def positive_upper_width(row: ShapeDBProfile) -> float:
    """Return the area derivative for a uniform lift of positive roof ordinates."""
    return (
        math.fsum(
            (right_x - left_x) * ((left_y > 0) + (right_y > 0)) / 2
            for (left_x, left_y), (right_x, right_y) in pairwise(row.upper_m)
        )
        / FOOT_M
    )


def measured_deltas(row: ShapeDBProfile) -> tuple[float, float, float]:
    """Return sampled minus nominal departures in inches, inches and sq ft."""
    if row.sampled_span_m is None or row.sampled_rise_m is None or row.linear_area_m2 is None:
        msg = f"Missing measurements for {row.table_path} row {row.row_index_zero_based}."
        raise ValueError(msg)
    return (
        (row.sampled_span_m - row.nominal_span_m) / INCH_M,
        (row.sampled_rise_m - row.nominal_rise_m) / INCH_M,
        (row.linear_area_m2 - row.nominal_area_m2) / FOOT_M**2,
    )


def extent(values: list[float]) -> str:
    return f"[{min(values):.6f}, {max(values):.6f}]"


def concrete(rows: tuple[ShapeDBProfile, ...]) -> None:
    for category in (11, 12, 13):
        group = [
            row
            for row in rows
            if row.family == "Concrete Open-Bottom Arch" and f"/Category {category}/" in row.table_path
        ]
        widths = [positive_upper_width(row) for row in group]
        deltas = [measured_deltas(row)[2] for row in group]
        residuals = [delta + width / 2 for delta, width in zip(deltas, widths, strict=True)]
        print(f"Concrete category {category}, {len(group)} rows")
        print(f"  positive-ordinate width (ft)     {extent(widths)}")
        print(f"  sampled area delta (ft²)         {extent(deltas)}")
        print(f"  area delta after 6 in diagnostic {extent(residuals)}")


def metal_boxes(rows: tuple[ShapeDBProfile, ...]) -> None:
    for material in ("Corrugated Steel", "Corrugated Aluminum"):
        group = [row for row in rows if row.family == "Metal Box" and row.material == material]
        excluded = [
            row
            for row in group
            if row.geometry_flags or (material == "Corrugated Aluminum" and row.row_index_zero_based == 83)
        ]
        usable = [row for row in group if row not in excluded]
        span, rise, area = map(list, zip(*(measured_deltas(row) for row in usable), strict=True))
        relative_area = [100 * delta * FOOT_M**2 / row.nominal_area_m2 for delta, row in zip(area, usable, strict=True)]
        print(f"Metal Box / {material}, {len(usable)} of {len(group)} rows")
        print(f"  excluded rows          {[row.row_index_zero_based for row in excluded]}")
        print(f"  span delta (in)        {extent(span)}")
        print(f"  rise delta (in)        {extent(rise)}")
        print(f"  area delta (ft²)       {extent(area)}")
        print(f"  relative area delta (%) {extent(relative_area)}")


def corrugated_arches(rows: tuple[ShapeDBProfile, ...]) -> None:
    groups = {
        material: {
            row.row_index_zero_based: row
            for row in rows
            if row.family == "Arch, Open Bottom" and row.material == material
        }
        for material in ("Corrugated Steel", "Corrugated Aluminum")
    }
    steel, aluminum = groups.values()
    anomalies = {39: 38, 42: 41}
    regular = [row for index, row in steel.items() if index not in anomalies]
    same_profiles = all(
        row.upper_m == aluminum[row.row_index_zero_based].upper_m
        and row.lower_m == aluminum[row.row_index_zero_based].lower_m
        for row in regular
    )
    span, rise, area = map(list, zip(*(measured_deltas(row) for row in regular), strict=True))
    relative_area = [100 * delta * FOOT_M**2 / row.nominal_area_m2 for delta, row in zip(area, regular, strict=True)]
    print(f"Corrugated Open Bottom, {len(regular)} regular steel profiles")
    print(f"  same decoded envelopes in aluminum: {same_profiles}")
    print(f"  span delta (in)        {extent(span)}")
    print(f"  rise delta (in)        {extent(rise)}")
    print(f"  area delta (ft²)       {extent(area)}")
    print(f"  relative area delta (%) {extent(relative_area)}")
    print(f"  |relative area delta| > 0.5%: {sum(abs(delta) > 0.5 for delta in relative_area)}")
    for index, preceding in anomalies.items():
        same_x = [x for x, _ in steel[index].upper_m] == [x for x, _ in steel[preceding].upper_m]
        print(f"  steel row {index} deltas {measured_deltas(steel[index])}")
        print(f"    same x stations as steel row {preceding}: {same_x}")
        print(f"    aluminum flags: {aluminum[index].geometry_flags}")


def main() -> None:
    source = Path(__file__).resolve().parents[1] / "reference_docs/catalogue/shape_catalogue.json"
    rows = extract_shapedb_profiles(source)
    concrete(rows)
    metal_boxes(rows)
    corrugated_arches(rows)


if __name__ == "__main__":
    main()
