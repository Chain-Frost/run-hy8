"""Offline access to specific arch and metal box tables in the HY-8 8.0.1.2 ShapeDB."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum
from functools import cache

from ._catalogue import MATCH_TOLERANCE_M, SHAPEDB_SHA256, catalogue_rows
from .ellipse_catalogue import INCH_TO_METRE, SQUARE_FOOT_TO_SQUARE_METRE
from .units import FT_TO_METRES

ARCH_BOX_CATALOGUE_SOURCE_SHA256 = SHAPEDB_SHA256
ARCH_BOX_CATALOGUE_MATCH_TOLERANCE_M = MATCH_TOLERANCE_M


class ArchBoxCatalogueShape(StrEnum):
    """Native shape labels from the selected ShapeDB tables."""

    OPEN_BOTTOM_ARCH = "Arch, Open Bottom"
    CONCRETE_OPEN_BOTTOM_ARCH = "Concrete Open-Bottom Arch"
    HIGH_PROFILE_ARCH = "High-Profile Arch"
    LOW_PROFILE_ARCH = "Low-Profile Arch"
    METAL_BOX = "Metal Box"


class ArchBoxCatalogueMaterial(StrEnum):
    """Native material labels from the selected ShapeDB tables."""

    CONCRETE = "Concrete"
    CORRUGATED_ALUMINUM = "Corrugated Aluminum"
    CORRUGATED_STEEL = "Corrugated Steel"


@dataclass(frozen=True, slots=True)
class ArchBoxCatalogueSize:
    """One ShapeDB parameter row in native units, with SI length and area properties.

    A value of None identifies an absent parameter. Concrete open-bottom rows
    retain blank Notes as an empty string and store Span To Rise exactly as
    extracted, with no rescaling or recomputation.
    """

    shape: ArchBoxCatalogueShape
    material: ArchBoxCatalogueMaterial
    table_path: str
    row_index_zero_based: int
    rise_ft: float
    area_ft2: float
    span_ft: float | None
    max_span_ft: float | None
    bottom_span_ft: float | None
    span_to_rise_native: float | None
    notes: str | None
    span_in: float | None
    rise_in: float
    max_span_in: float | None
    bottom_span_in: float | None

    @property
    def rise_m(self) -> float:
        """Return the catalogue rise in metres."""
        return self.rise_ft * FT_TO_METRES + self.rise_in * INCH_TO_METRE

    @property
    def area_m2(self) -> float:
        """Return the catalogue area in square metres."""
        return self.area_ft2 * SQUARE_FOOT_TO_SQUARE_METRE

    @property
    def span_m(self) -> float | None:
        """Return the native Span in metres, when present."""
        return None if self.span_ft is None else self.span_ft * FT_TO_METRES + (self.span_in or 0.0) * INCH_TO_METRE

    @property
    def max_span_m(self) -> float | None:
        """Return the native Max Span in metres, when present."""
        return (
            None
            if self.max_span_ft is None
            else self.max_span_ft * FT_TO_METRES + (self.max_span_in or 0.0) * INCH_TO_METRE
        )

    @property
    def bottom_span_m(self) -> float | None:
        """Return the native Bottom Span in metres, when present."""
        return (
            None
            if self.bottom_span_ft is None
            else self.bottom_span_ft * FT_TO_METRES + (self.bottom_span_in or 0.0) * INCH_TO_METRE
        )


@cache
def _catalogue() -> dict[tuple[ArchBoxCatalogueShape, ArchBoxCatalogueMaterial], tuple[ArchBoxCatalogueSize, ...]]:
    rows: dict[tuple[ArchBoxCatalogueShape, ArchBoxCatalogueMaterial], list[ArchBoxCatalogueSize]] = {}
    reader = catalogue_rows(
        "_arch_box_catalogue.csv",
        "table_path,row_index_zero_based,Span,Rise,Area,Span To Rise,Notes,Max Span,Bottom Span,Span 2,Rise 2,Max Span 2,Bottom Span 2",
    )
    for (
        path,
        row_index,
        span,
        rise,
        area,
        span_to_rise,
        notes,
        max_span,
        bottom_span,
        span_in,
        rise_in,
        max_in,
        bottom_in,
    ) in reader:
        _, shape_name, material_name, *_ = path.split("/")
        shape = ArchBoxCatalogueShape(shape_name)
        material = ArchBoxCatalogueMaterial(material_name)
        size = ArchBoxCatalogueSize(
            shape=shape,
            material=material,
            table_path=path,
            row_index_zero_based=int(row_index),
            rise_ft=float(rise),
            span_in=float(span_in) if span_in else None,
            rise_in=float(rise_in),
            max_span_in=float(max_in) if max_in else None,
            bottom_span_in=float(bottom_in) if bottom_in else None,
            area_ft2=float(area),
            span_ft=float(span) if span else None,
            max_span_ft=float(max_span) if max_span else None,
            bottom_span_ft=float(bottom_span) if bottom_span else None,
            span_to_rise_native=float(span_to_rise) if span_to_rise else None,
            notes=notes if shape is ArchBoxCatalogueShape.CONCRETE_OPEN_BOTTOM_ARCH else None,
        )
        rows.setdefault((shape, material), []).append(size)
    return {key: tuple(entries) for key, entries in rows.items()}


def arch_box_catalogue_for(
    *,
    shape: ArchBoxCatalogueShape,
    material: ArchBoxCatalogueMaterial,
) -> tuple[ArchBoxCatalogueSize, ...]:
    """Return all rows for the shape and material in source order."""
    return _catalogue().get((ArchBoxCatalogueShape(shape), ArchBoxCatalogueMaterial(material)), ())


def find_arch_box_catalogue_sizes(
    *,
    shape: ArchBoxCatalogueShape,
    material: ArchBoxCatalogueMaterial,
    rise_m: float,
    span_m: float | None = None,
    max_span_m: float | None = None,
    bottom_span_m: float | None = None,
    tolerance_m: float = ARCH_BOX_CATALOGUE_MATCH_TOLERANCE_M,
) -> tuple[ArchBoxCatalogueSize, ...]:
    """Return all rows within the absolute SI tolerance for each supplied dimension.

    Open-bottom arches and metal boxes use span_m. High- and
    low-profile arches use max_span_m and optionally accept bottom_span_m.
    An unsupported size or shape-material combination returns an empty tuple.
    """
    for dimension in (rise_m, span_m, max_span_m, bottom_span_m):
        if dimension is not None and (not math.isfinite(dimension) or dimension <= 0.0):
            msg = "Arch and metal box catalogue dimensions must be positive and finite."
            raise ValueError(msg)
    if not math.isfinite(tolerance_m) or tolerance_m < 0.0:
        msg = "Arch and metal box catalogue tolerance must be finite and non-negative."
        raise ValueError(msg)

    shape = ArchBoxCatalogueShape(shape)
    is_profile = shape in {ArchBoxCatalogueShape.HIGH_PROFILE_ARCH, ArchBoxCatalogueShape.LOW_PROFILE_ARCH}
    if is_profile:
        if max_span_m is None or span_m is not None:
            msg = "High- and low-profile arches require max_span_m."
            raise ValueError(msg)
        width_m = max_span_m
    else:
        if span_m is None or max_span_m is not None or bottom_span_m is not None:
            msg = "Open-bottom arches and metal boxes require span_m alone for span."
            raise ValueError(msg)
        width_m = span_m

    return tuple(
        row
        for row in arch_box_catalogue_for(shape=shape, material=material)
        if abs(row.rise_m - rise_m) <= tolerance_m
        and _matches_dimension(row.max_span_m if is_profile else row.span_m, width_m, tolerance_m)
        and (bottom_span_m is None or _matches_dimension(row.bottom_span_m, bottom_span_m, tolerance_m))
    )


def _matches_dimension(actual: float | None, expected: float, tolerance_m: float) -> bool:
    return actual is not None and abs(actual - expected) <= tolerance_m


__all__: list[str] = [
    "ARCH_BOX_CATALOGUE_MATCH_TOLERANCE_M",
    "ARCH_BOX_CATALOGUE_SOURCE_SHA256",
    "ArchBoxCatalogueMaterial",
    "ArchBoxCatalogueShape",
    "ArchBoxCatalogueSize",
    "arch_box_catalogue_for",
    "find_arch_box_catalogue_sizes",
]
