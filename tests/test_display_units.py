"""Independent authoring and display selection, without invoking native HY-8."""

from __future__ import annotations

import json
from pathlib import Path
from subprocess import CompletedProcess
from typing import cast

import pytest

from run_hy8 import (
    CONCRETE_ELLIPSE_CATALOGUE,
    CulvertShape,
    EllipticalConcreteInlet,
    Hy8Executable,
    Hy8FileWriter,
    Hy8Project,
    UnitSystem,
    load_project_from_hy8,
    project_from_mapping,
)
from run_hy8.units import cfs_to_cms, cms_to_cfs, feet_to_metres, metres_to_feet
from scripts.validate_roadway import build_case, execute_case

from .sample_data import CONFIG_JSON


def _unit_card(path: Path) -> int:
    return int(
        next(line.split()[1] for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("UNITS "))
    )


def _hydraulic_cards(path: Path) -> list[str]:
    return [
        line for line in path.read_text(encoding="utf-8").splitlines() if not line.startswith(("UNITS ", "PROJDATE "))
    ]


@pytest.mark.parametrize("units", list(UnitSystem))
@pytest.mark.parametrize("display_units", [None, *UnitSystem])
def test_display_selection_changes_only_units_card(
    tmp_path: Path, units: UnitSystem, display_units: UnitSystem | None
) -> None:
    project = build_case("constant-free", units=units)
    # Exercise the catalogue geometry and explicit SI roadway coefficient in
    # both authoring systems; selecting display units must not affect either.
    entry = CONCRETE_ELLIPSE_CATALOGUE[8]
    barrel = project.crossings[0].culverts[0]
    barrel.shape = CulvertShape.ELLIPTICAL
    barrel.inlet_configuration = EllipticalConcreteInlet.SQUARE_EDGE_WITH_HEADWALL
    barrel.span = entry.span_m if units is UnitSystem.SI else entry.span_in / 12
    barrel.rise = entry.rise_m if units is UnitSystem.SI else entry.rise_in / 12
    barrel.manning_n_top = barrel.manning_n_bottom = None
    baseline = Hy8FileWriter(project).write(tmp_path / "baseline.hy8")
    assert _unit_card(baseline) == units.project_flag
    before = project.to_dict()
    assert "display_units" not in before

    project.display_units = display_units
    effective = display_units if display_units is not None else units
    assert project.effective_display_units is effective
    selected = Hy8FileWriter(project).write(tmp_path / "selected.hy8")
    assert _unit_card(selected) == effective.project_flag
    assert _hydraulic_cards(selected) == _hydraulic_cards(baseline)
    after = project.to_dict()
    if display_units is not None:
        assert after.pop("display_units") == display_units.name
    assert after == before

    legacy = load_project_from_hy8(selected)
    assert legacy.units is UnitSystem.SI
    assert legacy.display_units is None
    assert legacy.to_dict() == load_project_from_hy8(baseline).to_dict()
    observed = load_project_from_hy8(selected, preserve_display_units=True)
    assert observed.units is UnitSystem.SI
    assert observed.display_units is effective
    assert observed.crossings[0].culverts[0].span == pytest.approx(entry.span_m, abs=1e-6)
    assert observed.crossings[0].roadway.discharge_coefficient == pytest.approx(1.6, abs=3e-7)
    saved = Hy8FileWriter(observed).write(tmp_path / "regenerated.hy8")
    assert _unit_card(saved) == effective.project_flag
    assert load_project_from_hy8(saved).to_dict() == legacy.to_dict()


@pytest.mark.parametrize(
    ("label", "expected"),
    [("EN", UnitSystem.ENGLISH), (" english ", UnitSystem.ENGLISH), ("si", UnitSystem.SI), (None, None)],
)
def test_display_configuration_and_dict_roundtrip(label: str | None, expected: UnitSystem | None) -> None:
    config = json.loads(CONFIG_JSON)
    original = project_from_mapping(config)
    config["project"]["display_units"] = label
    configured = project_from_mapping(config)
    assert original.units is configured.units is UnitSystem.ENGLISH
    assert configured.display_units is expected
    payload = configured.to_dict()
    restored = Hy8Project.from_dict(json.loads(json.dumps(payload)))
    assert restored == configured
    if expected is None:
        assert "display_units" not in payload
        assert payload == original.to_dict()
    else:
        assert payload["display_units"] == expected.name
        assert payload["display_units"] == restored.display_units.name


@pytest.mark.parametrize("label", ["US", "metric", 0, False, [], {}])
def test_invalid_display_declaration_is_not_silently_replaced(label: object) -> None:
    config = json.loads(CONFIG_JSON)
    config["project"]["display_units"] = label
    with pytest.raises(ValueError, match="Unsupported unit system"):
        project_from_mapping(config)
    with pytest.raises(ValueError, match="Unsupported unit system"):
        Hy8Project.from_dict({"display_units": label})


@pytest.mark.parametrize("attribute", ["units", "display_units"])
def test_writer_rejects_invalid_runtime_unit_value(tmp_path: Path, attribute: str) -> None:
    project = build_case("constant-free")
    setattr(project, attribute, cast(UnitSystem, "SI"))
    with pytest.raises(ValueError, match=f"{attribute} must be a UnitSystem"):
        Hy8FileWriter(project).write(tmp_path / "invalid.hy8")
    assert not (tmp_path / "invalid.hy8").exists()


@pytest.mark.parametrize("payload", ["2", "SI", "1 0", "1\nUNITS 0", ""])
def test_reader_rejects_invalid_or_duplicate_preserved_display_flag(tmp_path: Path, payload: str) -> None:
    path = Hy8FileWriter(build_case("constant-free")).write(tmp_path / "original.hy8")
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("UNITS                1", f"UNITS {payload}"), encoding="utf-8")
    # Legacy callers did not consume the display flag; keep their behaviour.
    assert load_project_from_hy8(path).display_units is None
    with pytest.raises(ValueError, match="UNITS"):
        load_project_from_hy8(path, preserve_display_units=True)


def test_missing_display_flag_is_not_inferred(tmp_path: Path) -> None:
    path = Hy8FileWriter(build_case("constant-free")).write(tmp_path / "original.hy8")
    path.write_text("\n".join(_hydraulic_cards(path)), encoding="utf-8")
    project = load_project_from_hy8(path, preserve_display_units=True)
    assert project.units is UnitSystem.SI
    assert project.display_units is None
    assert project.effective_display_units is UnitSystem.SI


class _DisplayAwareStub(Hy8Executable):
    """Offline stand-in emitting equivalent report values using the selected units."""

    def __init__(self, display_units: UnitSystem, *, round_report_values: bool = False) -> None:
        self.display_units = display_units
        self.round_report_values = round_report_values
        self.exe_path = Path("fake.exe")

    def open_run_save(self, hy8_file: Path, *, check: bool = True) -> CompletedProcess[str]:
        del check
        project = load_project_from_hy8(hy8_file, preserve_display_units=True)
        assert project.units is UnitSystem.SI
        assert project.display_units is self.display_units
        crossing = project.crossings[0]
        flows = crossing.flow.sequence()
        english = self.display_units is UnitSystem.ENGLISH
        flow_label, depth_label = ("cfs", "ft") if english else ("cms", "m")
        q = [cms_to_cfs(flow) if english else flow for flow in flows]
        headwater = metres_to_feet(10.5) if english else 10.5
        if self.round_report_values:
            q = [round(value, 2) for value in q]
            headwater = round(headwater, 2)
        hy8_file.with_suffix(".rst").write_text(
            f"Dialog: Summary of Flows at Crossing - {crossing.name}\n"
            f"Total Discharge ({flow_label}), {', '.join(map(str, q))}\n"
            f"Headwater Elevation ({depth_label}), {', '.join(str(headwater) for _ in flows)}\n"
            f"Roadway Discharge ({flow_label}), {', '.join('0' for _ in flows)}\n",
            encoding="utf-8",
        )
        hy8_file.with_suffix(".rsql").write_text(
            f"Crossing: {crossing.name}\n"
            + "".join(
                f"FlowProfileName: {i}\nFlowProfileFlow: {cms_to_cfs(flow)}\nHeadwaterToDepth: 1.2\nEndFlowProfile: 0\n"
                for i, flow in enumerate(flows)
            ),
            encoding="utf-8",
        )
        return CompletedProcess([], 0, stdout="", stderr="")


@pytest.mark.parametrize("units", list(UnitSystem))
@pytest.mark.parametrize("display_units", list(UnitSystem))
def test_hydraulic_wrapper_preserves_display_and_normalizes_returned_results(
    tmp_path: Path, units: UnitSystem, display_units: UnitSystem
) -> None:
    project = build_case("constant-free", units=units)
    project.display_units = display_units
    requested = 2.0
    flow_si = requested if units is UnitSystem.SI else cfs_to_cms(requested)
    results = project.hw_from_q(requested, workspace=tmp_path, hy8=_DisplayAwareStub(display_units))
    result = results[project.crossings[0].name]
    assert result.requested_flow == requested
    assert result.computed_flow == pytest.approx(flow_si, abs=1e-7)
    assert result.computed_headwater == pytest.approx(10.5)
    assert result.row is not None
    assert result.row.headwater_to_depth_ratio == pytest.approx(1.2)
    assert _unit_card(next(tmp_path.rglob("*.hy8"))) == display_units.project_flag
    assert project.units is units
    assert project.display_units is display_units


@pytest.mark.parametrize("display_units", list(UnitSystem))
def test_roadway_display_validation_script_uses_project_selector(tmp_path: Path, display_units: UnitSystem) -> None:
    project = build_case("constant-free")
    evidence = execute_case(project, tmp_path, _DisplayAwareStub(display_units), display_units)
    assert evidence["saved_inputs_verified"] is True
    assert evidence["report_roundtrip_equal"] is True
    assert _unit_card(tmp_path / "authored.hy8") == display_units.project_flag
    assert _unit_card(tmp_path / "roundtrip.hy8") == display_units.project_flag
    assert project.display_units is None


@pytest.mark.parametrize("display_units", list(UnitSystem))
def test_rounded_display_report_uses_source_flow_precision(tmp_path: Path, display_units: UnitSystem) -> None:
    project = build_case("constant-free")
    project.display_units = display_units
    result = project.hw_from_q(2.0, workspace=tmp_path, hy8=_DisplayAwareStub(display_units, round_report_values=True))[
        project.crossings[0].name
    ]
    english = display_units is UnitSystem.ENGLISH
    flow_tolerance = cfs_to_cms(0.005) if english else 0.005
    headwater_tolerance = feet_to_metres(0.005) if english else 0.005
    assert result.computed_flow == pytest.approx(2.0, abs=flow_tolerance)
    assert result.computed_headwater == pytest.approx(10.5, abs=headwater_tolerance)
    assert result.row is not None
    assert result.row.headwater_to_depth_ratio == pytest.approx(1.2)
    if english:
        assert result.computed_flow != 2.0  # Equivalent physical input, different display rounding.
