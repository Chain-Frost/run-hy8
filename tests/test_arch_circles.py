"""Regression checks for experimental High- and Low-Profile Arch circles."""

import math
from dataclasses import replace
from pathlib import Path

import pytest

from run_hy8.shapedb_profiles import ShapeDBProfile, extract_shapedb_profiles
from scripts.arch_circles import Arc, circle_area_m2, reconstruct_arch

_SOURCE = Path(__file__).resolve().parents[1] / "reference_docs" / "catalogue" / "shape_catalogue.json"
_FOOT = 0.3048


@pytest.fixture(scope="module")
def profiles() -> tuple[ShapeDBProfile, ...]:
    return extract_shapedb_profiles(_SOURCE)


def test_arc_area_including_negative_station_increment() -> None:
    radius = 2.5
    upper = Arc(0, 0, radius, math.pi / 2, 0)
    lower = Arc(0, 0, radius, 0, -math.pi / 2)
    assert upper.area_under() == pytest.approx(math.pi * radius**2 / 4)
    assert lower.area_under() == pytest.approx(upper.area_under())


def test_high_profile_matches_published_circles(profiles: tuple[ShapeDBProfile, ...]) -> None:
    row = next(r for r in profiles if r.family == "High-Profile Arch")
    model = reconstruct_arch(row)
    assert model is not None
    assert [arc.radius / _FOOT for arc in model.arcs] == pytest.approx([13 + 1 / 12, 4.5, 13 + 1 / 12], abs=1 / 24)
    for left, right in zip(model.arcs[:-1], model.arcs[1:], strict=True):
        assert left.end == right.start
        assert left.point(left.end) == pytest.approx(right.point(right.start))
    assert circle_area_m2(row) == pytest.approx(152 * _FOOT**2, rel=0.002)
    assert circle_area_m2(replace(row, nominal_area_m2=0)) == circle_area_m2(row)


def test_only_reconciled_high_rows_supply_areas(profiles: tuple[ShapeDBProfile, ...]) -> None:
    high = tuple(r for r in profiles if r.family == "High-Profile Arch")
    low = tuple(r for r in profiles if r.family == "Low-Profile Arch")
    assert [r.row_index_zero_based for r in high if circle_area_m2(r) is None] == [18, 18]
    assert all(circle_area_m2(r) is None for r in low)
    assert circle_area_m2(next(r for r in profiles if r.family == "Pipe Arch")) is None


@pytest.mark.parametrize(
    ("index", "added_span_mm", "strip_area_m2"),
    [(9, 39.0, 0.0142), (21, 50.7, 0.0239), (23, 72.7, 0.0477), (25, 72.2, 0.0471)],
)
def test_low_profile_recovers_missing_extrema(
    profiles: tuple[ShapeDBProfile, ...], index: int, added_span_mm: float, strip_area_m2: float
) -> None:
    row = next(r for r in profiles if r.family == "Low-Profile Arch" and r.row_index_zero_based == index)
    model = reconstruct_arch(row)
    assert model is not None
    assert row.sampled_span_m is not None
    assert model.max_span_m == pytest.approx(row.nominal_span_m, abs=0.004)
    assert (model.max_span_m - row.sampled_span_m) * 1000 == pytest.approx(added_span_mm, abs=0.1)
    assert model.area_past_side_station(row.sampled_span_m) == pytest.approx(strip_area_m2, abs=0.0001)
    assert model.upper_sample_distance_m < 0.003
    assert model.lower_sample_distance_m > 0.08
    assert circle_area_m2(row) is None
