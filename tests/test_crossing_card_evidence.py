"""Check native crossing inputs against source nodes and unit arithmetic."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from run_hy8 import (
    CircularCorrugatedSteelInlet,
    CulvertMaterial,
    FlowDefinition,
    FlowMethod,
    Hy8FileWriter,
    RoadwaySurface,
    UnitSystem,
    load_project_from_hy8,
)
from scripts.validate_roadway import build_case

_CATALOGUE = Path(__file__).resolve().parents[1] / "reference_docs" / "catalogue" / "shape_catalogue.json"
_FOOT_M = 0.3048


@pytest.mark.parametrize(
    ("top", "bottom"),
    [(None, None), (0.027, None), (None, 0.028), (0.027, 0.028)],
)
def test_matched_si_crossing_cards(tmp_path: Path, top: float | None, bottom: float | None) -> None:
    # Source data are independent of the production Manning defaults registry.
    source = json.loads(_CATALOGUE.read_text(encoding="utf-8"))
    observed_n = source["nodes"]["/Circular/Corrugated Steel/Mannings"]["values"][0]
    expected_n = (observed_n if top is None else top, observed_n if bottom is None else bottom)
    project = build_case("constant-free", RoadwaySurface.PAVED)
    crossing = project.crossings[0]
    crossing.flow = FlowDefinition(method=FlowMethod.MIN_DESIGN_MAX, minimum=5.4, design=6, maximum=6.6)
    crossing.roadway.elevations = [60, 60]
    crossing.roadway.discharge_coefficient = None
    crossing.tailwater.constant_elevation = 10
    crossing.tailwater.invert_elevation = 9.5
    barrel = crossing.culverts[0]
    barrel.material = CulvertMaterial.CORRUGATED_STEEL
    barrel.inlet_configuration = CircularCorrugatedSteelInlet.SQUARE_EDGE_WITH_HEADWALL
    barrel.number_of_barrels = 3
    barrel.outlet_invert_elevation = 9.5
    barrel.outlet_invert_station = 40
    barrel.manning_n_top = top
    barrel.manning_n_bottom = bottom

    storage = []
    for display in (UnitSystem.SI, UnitSystem.ENGLISH):
        project.display_units = display
        path = Hy8FileWriter(project).write(tmp_path / f"crossing-{display.name}.hy8")
        cards = {
            fields[0]: fields[1:] for line in path.read_text(encoding="utf-8").splitlines() if (fields := line.split())
        }
        selected = {
            name: cards[name]
            for name in (
                "CULVERTMATERIAL",
                "INLETEDGETYPE71",
                "NUMBEROFBARRELS",
                "BARRELDATA",
                "DISCHARGERANGE",
                "ROADWAYSECDATA",
                "ROADWAYPOINT",
                "TWRATINGCURVE",
                "CHANNELGEOMETRY",
                "INVERTDATA",
            )
        }
        storage.append(selected)
        assert selected["CULVERTMATERIAL"] == ["2"]
        assert selected["INLETEDGETYPE71"] == ["2"]
        assert selected["NUMBEROFBARRELS"] == ["3"]
        assert "WEIRCOEFF" not in cards
        span_ft, rise_ft, n_top, n_bottom = map(float, selected["BARRELDATA"])
        assert (span_ft, rise_ft) == pytest.approx((1.2 / _FOOT_M,) * 2, rel=0, abs=5e-7)
        assert (n_top, n_bottom) == pytest.approx(expected_n, rel=0, abs=5e-7)
        assert float(selected["DISCHARGERANGE"][1]) == pytest.approx(6 / _FOOT_M**3, rel=0, abs=5e-7)
        for key in ("ROADWAYSECDATA", "ROADWAYPOINT"):
            assert float(selected[key][1]) == pytest.approx(60 / _FOOT_M, rel=0, abs=5e-7)
        assert float(selected["TWRATINGCURVE"][0]) == pytest.approx(10 / _FOOT_M, rel=0, abs=5e-7)
        assert float(selected["CHANNELGEOMETRY"][-1]) == pytest.approx(9.5 / _FOOT_M, rel=0, abs=5e-7)
        assert tuple(map(float, selected["INVERTDATA"])) == pytest.approx(
            (0, 10 / _FOOT_M, 40 / _FOOT_M, 9.5 / _FOOT_M), rel=0, abs=5e-7
        )

        saved = load_project_from_hy8(path).crossings[0]
        assert saved.flow.design == pytest.approx(6, rel=0, abs=2e-8)
        assert saved.roadway.crest_elevation() == pytest.approx(60, rel=0, abs=2e-7)
        assert saved.roadway.discharge_coefficient is None
        assert saved.tailwater.constant_elevation == pytest.approx(10, rel=0, abs=2e-7)
        assert saved.culverts[0].number_of_barrels == 3
        assert saved.culverts[0].inlet_configuration == CircularCorrugatedSteelInlet.SQUARE_EDGE_WITH_HEADWALL
        assert saved.culverts[0].resolved_manning_values() == pytest.approx(expected_n, rel=0, abs=5e-7)
    assert storage[0] == storage[1]
