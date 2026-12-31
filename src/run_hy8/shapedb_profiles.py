"""Extract experimental section envelopes from the pinned HY-8 8.0.1.2 ShapeDB export."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path
from typing import Any

from ._catalogue import SHAPEDB_SHA256

SHAPEDB_EXPORT_SHA256 = "fe8b9d7b8bd5c0ae8c6ae84a94ac0f37512e9c60561d7052146194cd0abc5ab2"
PROFILE_SCREEN_LIMIT = 0.005
PROFILE_FAMILIES = (
    "Arch, Open Bottom",
    "Concrete Open-Bottom Arch",
    "High-Profile Arch",
    "Low-Profile Arch",
    "Metal Box",
    "Pipe Arch",
)
_FOOT_M = 0.3048
_INCH_M = 0.0254
_POINT_TOLERANCE_M = 1e-6


@dataclass(frozen=True, slots=True)
class ShapeDBProfile:
    """A catalogue row with native provenance and interpreted SI envelope points.

    Upper and lower points are in source order and share the same x stations.
    Positive lower ordinates are retained for every family. The source alone
    does not establish shell wetted perimeter, bed roughness or embedment.
    """

    family: str
    material: str
    table_path: str
    geometry_path: str
    row_index_zero_based: int
    upper_m: tuple[tuple[float, float], ...]
    lower_m: tuple[tuple[float, float], ...]
    nominal_span_m: float
    nominal_rise_m: float
    nominal_area_m2: float
    bottom_span_m: float | None
    raw_dimensions: tuple[tuple[str, float], ...]
    closed_shell: bool
    sampled_span_m: float | None
    sampled_rise_m: float | None
    linear_area_m2: float | None
    geometry_flags: tuple[str, ...]
    reconciliation_flags: tuple[str, ...]

    @property
    def geometry_usable(self) -> bool:
        """Whether the sampled envelopes pass basic construction checks."""
        return not self.geometry_flags

    @property
    def flags(self) -> tuple[str, ...]:
        """Return geometry and nominal reconciliation findings together."""
        return self.geometry_flags + self.reconciliation_flags


def _combined_dimension_ft(
    nodes: dict[str, Any], table_path: str, name: str, feet_value: float, row_index: int
) -> float:
    """Combine a named feet parameter with its optional unlisted inch component."""
    path = f"{table_path}/Parameters/{name} 2"
    if f"{path}/Data" not in nodes:
        return feet_value

    inch_units = nodes[f"{path}/English Units"]["values"]
    if inch_units != ["in"]:
        msg = f"Unexpected dimension component units for {path}: {inch_units!r}"
        raise ValueError(msg)
    return feet_value + nodes[f"{path}/Data"]["values"][row_index] / 12


def extract_shapedb_profiles(source: str | Path) -> tuple[ShapeDBProfile, ...]:
    """Read all six candidate families from the pinned lossless JSON extraction.

    Pass `reference_docs/catalogue/shape_catalogue.json` from a source checkout,
    or a byte-identical copy. This accepts LF or CRLF line endings. No HY-8
    installation, HDF5 reader or independent solver is needed.
    """
    content = Path(source).read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(content.replace(b"\n", b"\r\n")).hexdigest() != SHAPEDB_EXPORT_SHA256:
        msg = "ShapeDB JSON export differs from the pinned HY-8 8.0.1.2 extraction."
        raise ValueError(msg)
    payload = json.loads(content)
    if payload["source"]["sha256"] != SHAPEDB_SHA256:
        msg = "Unexpected ShapeDB source digest in the export."
        raise ValueError(msg)

    tables = [table for table in payload["catalogue_tables"] if table["path"].split("/")[1] in PROFILE_FAMILIES]
    nodes = payload["nodes"]
    return tuple(row for table in tables for row in _table_profiles(nodes, table))


def _table_profiles(nodes: dict[str, Any], table: dict[str, Any]) -> tuple[ShapeDBProfile, ...]:
    table_path = table["path"]
    family, material = table_path.split("/")[1:3]
    geometry_path = table["geometry_path"]
    node = nodes[geometry_path]
    count = table["row_count"]
    if node["shape"] != [19, 3, count] or table["units"] != ["English"]:
        msg = f"Unexpected geometry dimensions or table units at {table_path}."
        raise ValueError(msg)

    named = table["parameters"]
    span_name = "Max Span" if "Max Span" in named else "Span"
    dimension_names = (span_name, "Rise", "Bottom Span")
    dimension_units = "in" if family == "Pipe Arch" else "ft"
    for name in dimension_names:
        if name in named and named[name]["english_units"] != [dimension_units]:
            msg = f"Unexpected {name} unit at {table_path}."
            raise ValueError(msg)
    if named["Area"]["english_units"] != ["ft^2"]:
        msg = f"Unexpected area unit at {table_path}."
        raise ValueError(msg)

    rows: list[ShapeDBProfile] = []
    for index in range(count):
        values = node["values"]
        points = tuple((x[index], upper[index], lower[index]) for x, upper, lower in values)
        while points and points[-1] == (0.0, 0.0, 0.0):
            points = points[:-1]
        raw_dimensions = {
            name: named[name]["values"][index]
            for name in (*dimension_names, "Area", "Br", "Tr", "Cr", "B")
            if name in named
        }
        dimensions: dict[str, float] = {}
        for name in dimension_names:
            if name not in raw_dimensions:
                continue
            value = raw_dimensions[name]
            if dimension_units == "in":
                dimensions[name] = value * _INCH_M
            else:
                dimensions[name] = _combined_dimension_ft(nodes, table_path, name, value, index) * _FOOT_M
                component = f"{table_path}/Parameters/{name} 2/Data"
                if component in nodes:
                    raw_dimensions[f"{name} 2"] = nodes[component]["values"][index]

        upper_m = tuple((x * _FOOT_M, y * _FOOT_M) for x, y, _ in points)
        lower_m = tuple((x * _FOOT_M, y * _FOOT_M) for x, _, y in points)
        closed_shell = family == "Pipe Arch"
        flags, span, rise, area = _measure(points, closed_shell=closed_shell)
        nominal_span = dimensions[span_name]
        nominal_rise = dimensions["Rise"]
        nominal_area = raw_dimensions["Area"] * _FOOT_M**2
        reconciliation = tuple(
            name
            for name, actual, nominal in (
                ("span_discrepancy", span, nominal_span),
                ("rise_discrepancy", rise, nominal_rise),
                ("linear_area_discrepancy", area, nominal_area),
            )
            if actual is not None and abs(actual / nominal - 1) > PROFILE_SCREEN_LIMIT
        )
        rows.append(
            ShapeDBProfile(
                family=family,
                material=material,
                table_path=table_path,
                geometry_path=geometry_path,
                row_index_zero_based=index,
                upper_m=upper_m,
                lower_m=lower_m,
                nominal_span_m=nominal_span,
                nominal_rise_m=nominal_rise,
                nominal_area_m2=nominal_area,
                bottom_span_m=dimensions.get("Bottom Span"),
                raw_dimensions=tuple(raw_dimensions.items()),
                closed_shell=closed_shell,
                sampled_span_m=span,
                sampled_rise_m=rise,
                linear_area_m2=area,
                geometry_flags=flags,
                reconciliation_flags=reconciliation,
            )
        )
    return tuple(rows)


def _measure(
    points: tuple[tuple[float, float, float], ...], *, closed_shell: bool
) -> tuple[tuple[str, ...], float | None, float | None, float | None]:
    if len(points) < 3:
        return ("missing_geometry",), None, None, None
    if any(not math.isfinite(value) for point in points for value in point):
        return ("nonfinite_coordinate",), None, None, None

    x, upper, lower = zip(*points, strict=True)
    increments = tuple(right - left for left, right in pairwise(x))
    gaps = tuple(high - low for high, low in zip(upper, lower, strict=True))
    span = (max(x) - min(x)) * _FOOT_M
    rise = (max(upper) - min(lower)) * _FOOT_M
    flags = tuple(
        name
        for name, problem in (
            ("decreasing_x", min(increments) < 0),
            ("repeated_x", min(abs(value) for value in increments) == 0),
            ("negative_coordinate", min(*x, *upper, *lower) < 0),
            ("crossed_envelopes", min(gaps) < 0),
            ("closed_endpoint_gap", closed_shell and max(gaps[0], gaps[-1]) * _FOOT_M > _POINT_TOLERANCE_M),
            ("zero_span_or_rise", span <= 0 or rise <= 0),
        )
        if problem
    )
    if min(increments) < 0 or min(gaps) < 0:
        return flags, span, rise, None
    average_gaps = ((left + right) / 2 for left, right in pairwise(gaps))
    area = math.fsum(width * gap for width, gap in zip(increments, average_gaps, strict=True)) * _FOOT_M**2
    return flags, span, rise, area
