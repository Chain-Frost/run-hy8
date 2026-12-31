"""Version-pinned offline tests for candidate geometry evidence."""

from collections import Counter
from pathlib import Path

import pytest

from run_hy8.shapedb_profiles import ShapeDBProfile, extract_shapedb_profiles

_SOURCE = Path(__file__).resolve().parents[1] / "reference_docs" / "catalogue" / "shape_catalogue.json"


@pytest.fixture(scope="module")
def profiles() -> tuple[ShapeDBProfile, ...]:
    """Load the source export once for geometry checks."""
    return extract_shapedb_profiles(_SOURCE)


def test_every_candidate_family_and_source_row_is_preserved(profiles: tuple[ShapeDBProfile, ...]) -> None:
    assert Counter(row.family for row in profiles) == {
        "Arch, Open Bottom": 122,
        "Concrete Open-Bottom Arch": 319,
        "High-Profile Arch": 72,
        "Low-Profile Arch": 52,
        "Metal Box": 223,
        "Pipe Arch": 226,
    }
    assert len({(row.table_path, row.row_index_zero_based) for row in profiles}) == len(profiles)
    assert all(row.geometry_path == f"{row.table_path}/Geometry/Data" for row in profiles)
    assert sum(row.closed_shell for row in profiles) == 226


def test_concrete_open_arch_drops_padding_and_preserves_left_origin(profiles: tuple[ShapeDBProfile, ...]) -> None:
    row = next(entry for entry in profiles if entry.family == "Concrete Open-Bottom Arch")
    assert row.row_index_zero_based == 0
    assert row.upper_m[0] == (0.0, 0.0)
    assert len(row.upper_m) == len(row.lower_m) == 11
    assert row.upper_m[-1] == pytest.approx((12 * 0.3048, 0.0))
    assert all(y == 0.0 for _, y in row.lower_m)
    assert row.linear_area_m2 == pytest.approx(41.15850 * 0.3048**2, rel=1e-6)


def test_nominal_and_sampled_crown_use_distinct_native_unit_rules(profiles: tuple[ShapeDBProfile, ...]) -> None:
    arch = next(entry for entry in profiles if entry.family == "Arch, Open Bottom")
    assert dict(arch.raw_dimensions)["Rise 2"] == 9.5
    assert arch.nominal_rise_m == pytest.approx(21.5 * 0.0254)
    assert arch.sampled_rise_m == pytest.approx(1.79 * 0.3048)
    assert arch.geometry_usable

    pipe = next(entry for entry in profiles if entry.family == "Pipe Arch")
    assert dict(pipe.raw_dimensions)["Rise"] == 68
    assert pipe.nominal_rise_m == pytest.approx(68 * 0.0254)
    assert pipe.upper_m[9] == pytest.approx((79 / 24 * 0.3048, 68 * 0.0254))
    assert pipe.lower_m[0][1] == pytest.approx(dict(pipe.raw_dimensions)["B"] * 0.0254)


def test_missing_nonmonotone_repeated_and_discrepant_profiles(profiles: tuple[ShapeDBProfile, ...]) -> None:
    missing = [row for row in profiles if "missing_geometry" in row.flags]
    assert [(row.family, row.material, row.row_index_zero_based) for row in missing] == [
        ("Arch, Open Bottom", "Corrugated Aluminum", 39),
        ("Arch, Open Bottom", "Corrugated Aluminum", 42),
    ]
    assert all(not row.geometry_usable and row.linear_area_m2 is None for row in missing)
    backtracking = [row for row in profiles if "decreasing_x" in row.flags]
    assert len(backtracking) == 1
    assert backtracking[0].geometry_flags == ("decreasing_x", "negative_coordinate")
    assert backtracking[0].linear_area_m2 is None
    assert sum("repeated_x" in row.geometry_flags for row in profiles) == 9

    steel_box = next(row for row in profiles if row.family == "Metal Box" and row.material == "Corrugated Steel")
    assert steel_box.geometry_usable
    assert steel_box.nominal_span_m == pytest.approx(116 * 0.0254)
    assert steel_box.sampled_span_m == pytest.approx(9.84 * 0.3048)
    assert steel_box.reconciliation_flags == ("span_discrepancy", "rise_discrepancy", "linear_area_discrepancy")


def test_open_high_profile_preserves_positive_lower_envelope(profiles: tuple[ShapeDBProfile, ...]) -> None:
    row = next(entry for entry in profiles if entry.family == "High-Profile Arch")
    assert not row.closed_shell
    assert row.bottom_span_m == pytest.approx(19.5 * 0.3048)
    assert row.lower_m[0][1] == pytest.approx(2.55 * 0.3048)
    assert row.lower_m[9][1] == 0.0
    assert row.linear_area_m2 == pytest.approx(151.06550 * 0.3048**2, rel=1e-6)


def test_unpinned_export_is_rejected(tmp_path: Path) -> None:
    candidate = tmp_path / _SOURCE.name
    candidate.write_bytes(_SOURCE.read_bytes() + b" ")
    with pytest.raises(ValueError, match="differs from the pinned"):
        extract_shapedb_profiles(candidate)
