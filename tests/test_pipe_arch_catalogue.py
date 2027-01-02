"""Offline checks against the version-pinned HY-8 Pipe Arch export."""

from __future__ import annotations

import csv
import math
from pathlib import Path

import pytest

from run_hy8 import (
    PIPE_ARCH_CATALOGUE_SOURCE_SHA256,
    PipeArchMaterial,
    find_pipe_arch_catalogue_sizes,
    pipe_arch_catalogue_for_material,
)

REFERENCE_DIR = Path(__file__).resolve().parents[1] / "reference_docs"


@pytest.mark.parametrize(
    ("material", "count"),
    [
        (PipeArchMaterial.CONCRETE, 17),
        (PipeArchMaterial.STEEL_OR_ALUMINUM, 51),
        (PipeArchMaterial.STEEL_STRUCTURAL_PLATE, 66),
        (PipeArchMaterial.ALUMINUM_STRUCTURAL_PLATE, 92),
    ],
)
def test_catalogue_covers_all_source_rows(material: PipeArchMaterial, count: int) -> None:
    source = REFERENCE_DIR / "catalogue/catalogue_sizes.csv"
    with source.open(encoding="utf-8", newline="") as handle:
        rows = [row for row in csv.DictReader(handle) if row["table_path"].startswith(f"/Pipe Arch/{material.value}/")]
    entries = pipe_arch_catalogue_for_material(material)

    assert len(entries) == count
    for entry, row in zip(entries, rows, strict=True):
        assert entry.material is material
        assert entry.table_path == row["table_path"]
        assert entry.row_index_zero_based == int(row["row_index_zero_based"])
        assert (
            entry.span_in,
            entry.rise_in,
            entry.area_ft2,
            entry.manning_n,
            entry.br_in,
            entry.tr_in,
            entry.cr_in,
            entry.b_in,
        ) == tuple(float(row[key]) for key in ("Span", "Rise", "Area", "Mannings n", "Br", "Tr", "Cr", "B"))


def test_catalogue_provenance_and_si_conversion() -> None:
    assert (REFERENCE_DIR / "ShapeDB.dat.sha256").read_text().split()[0] == PIPE_ARCH_CATALOGUE_SOURCE_SHA256
    (entry,) = find_pipe_arch_catalogue_sizes(0.4572, 0.2794, material=PipeArchMaterial.CONCRETE)
    assert entry.span_m == pytest.approx(0.4572)
    assert entry.rise_m == pytest.approx(0.2794)
    assert entry.area_m2 == pytest.approx(1.092 * 0.09290304)
    assert entry.manning_n == pytest.approx(0.012)
    assert entry.geometry_m == pytest.approx((0.580898, 0.269748, 0.102362, 0.119126))


def test_lookup_preserves_ambiguous_matches() -> None:
    first, second = find_pipe_arch_catalogue_sizes(
        73.0 * 0.0254, 55.0 * 0.0254, material=PipeArchMaterial.STEEL_OR_ALUMINUM
    )

    assert first.table_path.endswith("/Category 1/Sub Category 3")
    assert first.row_index_zero_based == 2
    assert second.table_path.endswith("/Category 2/Sub Category 3")
    assert second.row_index_zero_based == 5
    assert first.area_m2 != second.area_m2
    assert first.geometry_m != second.geometry_m


def test_lookup_respects_material_orientation_and_tolerance() -> None:
    material = PipeArchMaterial.CONCRETE
    assert find_pipe_arch_catalogue_sizes(0.2794, 0.4572, material=material) == ()
    assert find_pipe_arch_catalogue_sizes(0.458, 0.2794, material=material) == ()
    assert find_pipe_arch_catalogue_sizes(0.4572, 0.2794, material=PipeArchMaterial.STEEL_STRUCTURAL_PLATE) == ()
    assert find_pipe_arch_catalogue_sizes(0.457201, 0.2794, material=material)
    assert find_pipe_arch_catalogue_sizes(0.457201, 0.2794, material=material, tolerance_m=0.0) == ()


@pytest.mark.parametrize("size", [0.0, -1.0, math.inf, math.nan])
def test_lookup_rejects_invalid_dimensions(size: float) -> None:
    with pytest.raises(ValueError, match="positive and finite"):
        find_pipe_arch_catalogue_sizes(size, 0.2794, material=PipeArchMaterial.CONCRETE)
    with pytest.raises(ValueError, match="positive and finite"):
        find_pipe_arch_catalogue_sizes(0.4572, size, material=PipeArchMaterial.CONCRETE)


@pytest.mark.parametrize("tolerance", [-1.0, math.inf, math.nan])
def test_lookup_rejects_invalid_tolerance(tolerance: float) -> None:
    with pytest.raises(ValueError, match="finite and non-negative"):
        find_pipe_arch_catalogue_sizes(0.4572, 0.2794, material=PipeArchMaterial.CONCRETE, tolerance_m=tolerance)
