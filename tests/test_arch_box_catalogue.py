"""Checks for the offline arch and metal box ShapeDB tables."""

import csv
import json
from pathlib import Path

import pytest

from run_hy8 import (
    ARCH_BOX_CATALOGUE_SOURCE_SHA256,
    ArchBoxCatalogueMaterial,
    ArchBoxCatalogueShape,
    arch_box_catalogue_for,
    find_arch_box_catalogue_sizes,
)

_REFERENCE = Path(__file__).resolve().parents[1] / "reference_docs" / "catalogue"


def test_arch_box_rows_match_pinned_shape_db_tables() -> None:
    extraction = json.loads((_REFERENCE / "shape_catalogue.json").read_text(encoding="utf-8"))
    assert extraction["source"]["sha256"] == ARCH_BOX_CATALOGUE_SOURCE_SHA256
    with (_REFERENCE / "catalogue_sizes.csv").open(encoding="utf-8", newline="") as handle:
        reference_rows = list(csv.DictReader(handle))

    seen = 0
    for shape in ArchBoxCatalogueShape:
        for material in ArchBoxCatalogueMaterial:
            expected = [row for row in reference_rows if row["table_path"].split("/")[1:3] == [shape, material]]
            actual = arch_box_catalogue_for(shape=shape, material=material)
            seen += len(actual)
            assert len(actual) == len(expected)
            for size, row in zip(actual, expected, strict=True):
                assert size.shape is shape
                assert size.material is material
                assert size.table_path == row["table_path"]
                assert size.row_index_zero_based == int(row["row_index_zero_based"])
                assert size.rise_ft == float(row["Rise"])
                assert size.area_ft2 == float(row["Area"])
                for value, parameter in (
                    (size.span_ft, "Span"),
                    (size.max_span_ft, "Max Span"),
                    (size.bottom_span_ft, "Bottom Span"),
                    (size.span_to_rise_native, "Span To Rise"),
                ):
                    assert value == (float(row[parameter]) if row[parameter] else None)
                assert size.notes == (
                    row["Notes"] if shape is ArchBoxCatalogueShape.CONCRETE_OPEN_BOTTOM_ARCH else None
                )
                for name, component, total in (
                    ("Span", size.span_in, size.span_m),
                    ("Max Span", size.max_span_in, size.max_span_m),
                    ("Bottom Span", size.bottom_span_in, size.bottom_span_m),
                    ("Rise", size.rise_in, size.rise_m),
                ):
                    node = extraction["nodes"].get(f"{size.table_path}/Parameters/{name} 2/Data")
                    inches = node["values"][size.row_index_zero_based] if node else None
                    assert component == inches
                    if row[name]:
                        assert total == pytest.approx((12 * float(row[name]) + (inches or 0)) * 0.0254)
                    else:
                        assert total is None
    assert seen == 788


def test_high_profile_matches_can_be_filtered_by_bottom_span() -> None:
    matches = find_arch_box_catalogue_sizes(
        shape=ArchBoxCatalogueShape.HIGH_PROFILE_ARCH,
        material=ArchBoxCatalogueMaterial.CORRUGATED_STEEL,
        max_span_m=6.9596,
        rise_m=4.445,
    )
    assert [row.row_index_zero_based for row in matches] == [3]
    assert [row.bottom_span_m for row in matches] == pytest.approx([6.0452])
    assert matches[0].span_m is None
    assert matches[0].area_m2 == pytest.approx(26.4773664)

    filtered = find_arch_box_catalogue_sizes(
        shape=ArchBoxCatalogueShape.HIGH_PROFILE_ARCH,
        material=ArchBoxCatalogueMaterial.CORRUGATED_STEEL,
        max_span_m=6.9596,
        rise_m=4.445,
        bottom_span_m=6.096,
    )
    assert not filtered


def test_low_profile_uses_all_three_inch_components() -> None:
    matches = find_arch_box_catalogue_sizes(
        shape=ArchBoxCatalogueShape.LOW_PROFILE_ARCH,
        material=ArchBoxCatalogueMaterial.CORRUGATED_ALUMINUM,
        max_span_m=6.1214,
        rise_m=2.286,
        bottom_span_m=6.0452,
    )
    assert [row.area_ft2 for row in matches] == [121]


def test_concrete_keeps_stored_ratios_and_notes_across_tables() -> None:
    matches = find_arch_box_catalogue_sizes(
        shape=ArchBoxCatalogueShape.CONCRETE_OPEN_BOTTOM_ARCH,
        material=ArchBoxCatalogueMaterial.CONCRETE,
        span_m=12.8016,
        rise_m=3.048,
    )
    assert len(matches) == 2
    assert len({row.table_path for row in matches}) == 2
    assert [row.span_to_rise_native for row in matches[:2]] == pytest.approx([4.2, 4.2])
    assert matches[0].notes == "The selected span to rise ratio is outside of the range tested."


def test_metal_box_uses_inches_and_applies_tolerance_per_dimension() -> None:
    arguments = {
        "shape": ArchBoxCatalogueShape.METAL_BOX,
        "material": ArchBoxCatalogueMaterial.CORRUGATED_STEEL,
    }
    matches = find_arch_box_catalogue_sizes(span_m=3.0734 + 1e-6, rise_m=1.016 + 1e-6, **arguments)
    assert [row.row_index_zero_based for row in matches] == [1]
    assert find_arch_box_catalogue_sizes(span_m=3.0734 - 3e-6, rise_m=1.016, **arguments) == ()
    assert find_arch_box_catalogue_sizes(span_m=0.9144, rise_m=3.048, **arguments) == ()


def test_lookup_validates_dimensions_and_shape_specific_span_arguments() -> None:
    with pytest.raises(ValueError, match="positive and finite"):
        find_arch_box_catalogue_sizes(
            shape=ArchBoxCatalogueShape.METAL_BOX,
            material=ArchBoxCatalogueMaterial.CORRUGATED_STEEL,
            rise_m=float("nan"),
            span_m=3.048,
        )
    with pytest.raises(ValueError, match="require max_span_m"):
        find_arch_box_catalogue_sizes(
            shape=ArchBoxCatalogueShape.LOW_PROFILE_ARCH,
            material=ArchBoxCatalogueMaterial.CORRUGATED_ALUMINUM,
            rise_m=2.4384,
            span_m=7.62,
        )
    with pytest.raises(ValueError, match="tolerance must be finite and non-negative"):
        find_arch_box_catalogue_sizes(
            shape=ArchBoxCatalogueShape.METAL_BOX,
            material=ArchBoxCatalogueMaterial.CORRUGATED_STEEL,
            rise_m=0.9144,
            span_m=3.048,
            tolerance_m=-1e-6,
        )
