"""Offline access to the Pipe Arch tables from the HY-8 8.0.1.2 ShapeDB."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum
from functools import cache

from ._catalogue import MATCH_TOLERANCE_M, SHAPEDB_SHA256, catalogue_rows
from .ellipse_catalogue import INCH_TO_METRE, SQUARE_FOOT_TO_SQUARE_METRE

PIPE_ARCH_CATALOGUE_SOURCE_SHA256 = SHAPEDB_SHA256
PIPE_ARCH_CATALOGUE_MATCH_TOLERANCE_M = MATCH_TOLERANCE_M


class PipeArchMaterial(StrEnum):
    """Material labels in the Pipe Arch catalogue."""

    STEEL_OR_ALUMINUM = "Steel or Aluminum"
    STEEL_STRUCTURAL_PLATE = "Steel Structural Plate"
    ALUMINUM_STRUCTURAL_PLATE = "Aluminum Structural Plate"
    CONCRETE = "Concrete"


@dataclass(frozen=True, slots=True)
class PipeArchCatalogueSize:
    """One native Pipe Arch row identified by its ShapeDB table and zero-based index."""

    material: PipeArchMaterial
    table_path: str
    row_index_zero_based: int
    span_in: float
    rise_in: float
    area_ft2: float
    manning_n: float
    br_in: float
    tr_in: float
    cr_in: float
    b_in: float

    @property
    def span_m(self) -> float:
        """Return the catalogue span in metres."""
        return self.span_in * INCH_TO_METRE

    @property
    def rise_m(self) -> float:
        """Return the catalogue rise in metres."""
        return self.rise_in * INCH_TO_METRE

    @property
    def area_m2(self) -> float:
        """Return the catalogue full-section area in square metres."""
        return self.area_ft2 * SQUARE_FOOT_TO_SQUARE_METRE

    @property
    def geometry_m(self) -> tuple[float, float, float, float]:
        """Return the native Br, Tr, Cr and B lengths in metres, in that order."""
        return (
            self.br_in * INCH_TO_METRE,
            self.tr_in * INCH_TO_METRE,
            self.cr_in * INCH_TO_METRE,
            self.b_in * INCH_TO_METRE,
        )


@cache
def _catalogue() -> dict[PipeArchMaterial, tuple[PipeArchCatalogueSize, ...]]:
    rows: dict[PipeArchMaterial, list[PipeArchCatalogueSize]] = {material: [] for material in PipeArchMaterial}
    reader = catalogue_rows(
        "_pipe_arch_catalogue.csv", "table_path,row_index_zero_based,Span,Rise,Area,Mannings n,Br,Tr,Cr,B"
    )
    for table_path, row_index, span, rise, area, manning_n, br, tr, cr, b in reader:
        material = PipeArchMaterial(table_path.split("/")[2])
        size = PipeArchCatalogueSize(
            material=material,
            table_path=table_path,
            row_index_zero_based=int(row_index),
            span_in=float(span),
            rise_in=float(rise),
            area_ft2=float(area),
            manning_n=float(manning_n),
            br_in=float(br),
            tr_in=float(tr),
            cr_in=float(cr),
            b_in=float(b),
        )
        rows[material].append(size)
    return {material: tuple(entries) for material, entries in rows.items()}


def pipe_arch_catalogue_for_material(material: PipeArchMaterial) -> tuple[PipeArchCatalogueSize, ...]:
    """Return the Pipe Arch catalogue rows for a material in source order."""
    return _catalogue()[PipeArchMaterial(material)]


def find_pipe_arch_catalogue_sizes(
    span_m: float,
    rise_m: float,
    *,
    material: PipeArchMaterial,
    tolerance_m: float = PIPE_ARCH_CATALOGUE_MATCH_TOLERANCE_M,
) -> tuple[PipeArchCatalogueSize, ...]:
    """Return all rows matching SI span and rise for the selected material.

    Apply an absolute tolerance independently to span and rise. An unsupported
    size returns an empty tuple. Identical dimensions in separate source rows
    can carry different geometry or roughness, so every matching row is returned.
    """
    if not math.isfinite(span_m) or not math.isfinite(rise_m) or span_m <= 0.0 or rise_m <= 0.0:
        msg = "Pipe Arch span and rise must be positive and finite."
        raise ValueError(msg)
    if not math.isfinite(tolerance_m) or tolerance_m < 0.0:
        msg = "Pipe Arch catalogue tolerance must be finite and non-negative."
        raise ValueError(msg)
    return tuple(
        entry
        for entry in pipe_arch_catalogue_for_material(material)
        if abs(entry.span_m - span_m) <= tolerance_m and abs(entry.rise_m - rise_m) <= tolerance_m
    )


__all__: list[str] = [
    "PIPE_ARCH_CATALOGUE_MATCH_TOLERANCE_M",
    "PIPE_ARCH_CATALOGUE_SOURCE_SHA256",
    "PipeArchCatalogueSize",
    "PipeArchMaterial",
    "find_pipe_arch_catalogue_sizes",
    "pipe_arch_catalogue_for_material",
]
