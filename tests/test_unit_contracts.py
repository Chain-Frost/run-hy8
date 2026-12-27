"""Regression coverage for project authoring and normalized hydraulic units."""

from __future__ import annotations

import json
from dataclasses import asdict, fields
from pathlib import Path
from typing import cast

import pytest

from run_hy8 import (
    CulvertBarrel,
    EllipticalCatalogueSize,
    FlowDefinition,
    Hy8CulvertResult,
    Hy8FileWriter,
    Hy8Project,
    Hy8ResultRow,
    HydraulicsResult,
    RoadwayProfile,
    TailwaterDefinition,
    UnitSystem,
    field_units,
    load_project_from_hy8,
    load_project_from_json,
)
from run_hy8.results import FlowProfile, Hy8CulvertSeries, Hy8Series
from run_hy8.units import CFS_TO_CMS, FT_TO_METRES

from .sample_data import CONFIG_JSON


@pytest.mark.parametrize(
    ("model_type", "fields_with_units"),
    [
        (
            CulvertBarrel,
            {
                "span",
                "rise",
                "inlet_invert_station",
                "inlet_invert_elevation",
                "outlet_invert_station",
                "outlet_invert_elevation",
                "roadway_station",
                "barrel_spacing",
                "manning_n_top",
                "manning_n_bottom",
            },
        ),
        (FlowDefinition, {"minimum", "design", "maximum", "user_values"}),
        (
            RoadwayProfile,
            {"width", "stations", "elevations", "discharge_coefficient"},
        ),
        (
            TailwaterDefinition,
            {"bottom_width", "sideslope", "channel_slope", "manning_n", "constant_elevation", "invert_elevation"},
        ),
        (HydraulicsResult, {"requested_flow", "requested_headwater", "computed_flow", "computed_headwater"}),
        (
            Hy8ResultRow,
            {
                "flow",
                "headwater_elevation",
                "velocity",
                "roadway_discharge",
                "headwater_depth",
                "headwater_to_depth_ratio",
            },
        ),
        (FlowProfile, {"flow", "headwater_depth", "headwater_to_depth_ratio"}),
        (
            Hy8CulvertResult,
            {
                "discharge",
                "inlet_control_depth",
                "outlet_control_depth",
                "full_length",
                "free_length",
                "outlet_velocity",
            },
        ),
    ],
)
def test_field_metadata_names_are_existing_physical_fields(
    model_type: type[object], fields_with_units: set[str]
) -> None:
    metadata = field_units(model_type, project_units=UnitSystem.SI)
    assert set(metadata) == fields_with_units
    assert set(metadata) <= {item.name for item in fields(model_type)}  # type: ignore[arg-type]


def test_units_require_project_context_and_preserve_empirical_conventions() -> None:
    with pytest.raises(TypeError, match="explicit project_units"):
        field_units(CulvertBarrel)
    with pytest.raises(KeyError, match="No unit metadata"):
        field_units(Hy8Project)

    for units, length, flow in [(UnitSystem.SI, "m", "m3/s"), (UnitSystem.ENGLISH, "ft", "ft3/s")]:
        barrel = field_units(CulvertBarrel, project_units=units)
        assert barrel["span"] == barrel["inlet_invert_elevation"] == length
        assert barrel["manning_n_top"] == "s/m^(1/3)"
        road = field_units(RoadwayProfile, project_units=units)
        assert road["elevations"] == length
        assert road["discharge_coefficient"] == "m^(1/2)/s"
        assert field_units(FlowDefinition, project_units=units)["user_values"] == flow
        helper = field_units(HydraulicsResult, project_units=units)
        assert helper["requested_flow"] == flow
        assert helper["computed_flow"] == "m3/s"
        assert helper["requested_headwater"] == length
        assert helper["computed_headwater"] == "m"
        assert field_units(Hy8ResultRow, project_units=units)["flow"] == "m3/s"
        assert field_units(Hy8ResultRow, project_units=units)["headwater_to_depth_ratio"] == "1"


def test_metadata_is_shared_and_does_not_add_serialized_fields() -> None:
    metadata = field_units(Hy8ResultRow)
    assert metadata is field_units(Hy8ResultRow)
    with pytest.raises(TypeError):
        cast(dict[str, str], metadata)["flow"] = "ft3/s"
    assert "units" not in asdict(Hy8ResultRow())
    assert "units" not in CulvertBarrel().to_dict()
    assert field_units(Hy8Series)["flow_tolerance_si"] == "m3/s"
    assert field_units(Hy8CulvertSeries) is field_units(Hy8CulvertResult)
    catalogue = field_units(EllipticalCatalogueSize)
    assert catalogue["span_in"] == "in"
    assert catalogue["area_ft2"] == "ft2"
    assert catalogue["span_m"] == "m"
    assert catalogue["area_m2"] == "m2"


def test_equivalent_json_projects_have_same_english_storage_and_si_reader_values(tmp_path: Path) -> None:
    # The legacy JSON setting controls both numeric authoring and the display flag.
    # Construct physically equivalent authored configurations using each setting.
    en = json.loads(CONFIG_JSON)
    si = json.loads(CONFIG_JSON)
    si["project"]["units"] = "SI"
    cross = si["crossings"][0]
    for key in ("minimum", "design", "maximum"):
        cross["flow"][key] *= CFS_TO_CMS
    cross["flow"]["user_values"] = [value * CFS_TO_CMS for value in cross["flow"]["user_values"]]
    for key in ("constant_elevation", "invert_elevation"):
        cross["tailwater"][key] *= FT_TO_METRES
    cross["roadway"]["width"] *= FT_TO_METRES
    for key in ("stations", "elevations"):
        cross["roadway"][key] = [value * FT_TO_METRES for value in cross["roadway"][key]]
    for barrel in cross["culverts"]:
        for key in ("span", "rise", "inlet_invert_elevation", "outlet_invert_elevation"):
            barrel[key] *= FT_TO_METRES

    files: list[Path] = []
    for config in (en, si):
        name = config["project"]["units"]
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(config), encoding="utf-8")
        project = load_project_from_json(path)
        files.append(Hy8FileWriter(project).write(tmp_path / f"{name}.hy8"))

    english, metric = [path.read_text(encoding="utf-8").splitlines() for path in files]
    assert next(line.split()[-1] for line in english if line.startswith("UNITS")) == "0"
    assert next(line.split()[-1] for line in metric if line.startswith("UNITS")) == "1"
    # Project timestamps may differ. Every other stored card must remain identical.
    assert [line for line in english if not line.startswith(("UNITS", "PROJDATE"))] == [
        line for line in metric if not line.startswith(("UNITS", "PROJDATE"))
    ]
    en_read, si_read = [load_project_from_hy8(path) for path in files]
    assert en_read.units == si_read.units == UnitSystem.SI
    assert en_read.to_dict() == si_read.to_dict()
    assert en_read.crossings[0].culverts[0].span == pytest.approx(4.0 * FT_TO_METRES)
    assert en_read.crossings[0].flow.design == pytest.approx(10.0 * CFS_TO_CMS)
