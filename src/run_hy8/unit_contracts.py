"""Canonical field-unit metadata for the supported public HY-8 contracts."""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from .classes_references import UnitSystem
from .ellipse_catalogue import EllipticalCatalogueSize
from .hydraulics import HydraulicsResult
from .models import CulvertBarrel, FlowDefinition, RoadwayProfile, TailwaterDefinition
from .results import FlowProfile, Hy8CulvertResult, Hy8CulvertSeries, Hy8ResultRow, Hy8Series

# HY-8 uses the same numerical Manning roughness in both project systems.
# Do not convert it as a length, slope, or dimensionless ratio.
_MANNING_N = "s/m^(1/3)"
_WEIR_COEFFICIENT = "m^(1/2)/s"


def _authored_fields(length: str, discharge: str) -> dict[type[object], Mapping[str, str]]:
    """Build the two existing project authoring contracts once per unit system."""
    return {
        CulvertBarrel: MappingProxyType(
            {
                "span": length,
                "rise": length,
                "inlet_invert_station": length,
                "inlet_invert_elevation": length,
                "outlet_invert_station": length,
                "outlet_invert_elevation": length,
                "roadway_station": length,
                "barrel_spacing": length,
                "manning_n_top": _MANNING_N,
                "manning_n_bottom": _MANNING_N,
            }
        ),
        FlowDefinition: MappingProxyType(
            {
                "minimum": discharge,
                "design": discharge,
                "maximum": discharge,
                "user_values": discharge,
            }
        ),
        TailwaterDefinition: MappingProxyType(
            {
                "bottom_width": length,
                "sideslope": f"{length}/{length}",
                "channel_slope": f"{length}/{length}",
                "manning_n": _MANNING_N,
                "constant_elevation": length,
                "invert_elevation": length,
            }
        ),
        RoadwayProfile: MappingProxyType(
            {
                "width": length,
                "stations": length,
                "elevations": length,
                "discharge_coefficient": _WEIR_COEFFICIENT,
            }
        ),
        HydraulicsResult: MappingProxyType(
            {
                "requested_flow": discharge,
                "requested_headwater": length,
                "computed_flow": "m3/s",
                "computed_headwater": "m",
            }
        ),
    }


_AUTHORED_FIELDS = {
    UnitSystem.SI: _authored_fields("m", "m3/s"),
    UnitSystem.ENGLISH: _authored_fields("ft", "ft3/s"),
}

_CULVERT_RESULTS: Mapping[str, str] = MappingProxyType(
    {
        "discharge": "m3/s",
        "inlet_control_depth": "m",
        "outlet_control_depth": "m",
        "full_length": "m",
        "free_length": "m",
        "outlet_velocity": "m/s",
    }
)
_FIXED_FIELDS: dict[type[object], Mapping[str, str]] = {
    Hy8CulvertSeries: _CULVERT_RESULTS,
    Hy8CulvertResult: _CULVERT_RESULTS,
    Hy8Series: MappingProxyType(
        {
            "flow": "m3/s",
            "flow_tolerance_si": "m3/s",
            "headwater": "m",
            "velocity": "m/s",
            "roadway": "m3/s",
        }
    ),
    Hy8ResultRow: MappingProxyType(
        {
            "flow": "m3/s",
            "headwater_elevation": "m",
            "velocity": "m/s",
            "roadway_discharge": "m3/s",
            "headwater_depth": "m",
            "headwater_to_depth_ratio": "1",
        }
    ),
    FlowProfile: MappingProxyType(
        {
            "flow": "m3/s",
            "headwater_depth": "m",
            "headwater_to_depth_ratio": "1",
        }
    ),
    EllipticalCatalogueSize: MappingProxyType(
        {
            "span_in": "in",
            "rise_in": "in",
            "area_ft2": "ft2",
            "manning_n": _MANNING_N,
            "br_in": "in",
            "tr_in": "in",
            "cr_in": "in",
            "b_in": "in",
            "span_m": "m",
            "rise_m": "m",
            "area_m2": "m2",
            "geometry_prefix_ft": "ft",
        }
    ),
}


def field_units(
    model_type: type[object],
    *,
    project_units: UnitSystem | None = None,
) -> Mapping[str, str]:
    """Return immutable unit metadata keyed by field name for an exact supported type.

    For authored models and HydraulicsResult, pass the parent project's unit
    system, or the unit system used for a standalone crossing. Parsed result
    rows and series always use SI, independently of project units; the ellipse
    catalogue exposes both original and converted fields.

    Metadata describes the contract, not a per-value source declaration or
    availability guarantee. List-valued fields describe the unit of each
    element. Identifiers, counts, text, nested values, raw report fields and
    unsupported tailwater rating-curve data are not assigned units here.

    Raises:
        TypeError: Missing or invalid project context for a contextual type.
        KeyError: The type has no supported unit metadata.
    """
    if model_type in _FIXED_FIELDS:
        return _FIXED_FIELDS[model_type]
    if model_type not in _AUTHORED_FIELDS[UnitSystem.SI]:
        msg = f"No unit metadata for {model_type.__name__}"
        raise KeyError(msg)
    if not isinstance(project_units, UnitSystem):
        msg = f"{model_type.__name__} requires an explicit project_units UnitSystem"
        raise TypeError(msg)
    return _AUTHORED_FIELDS[project_units][model_type]
