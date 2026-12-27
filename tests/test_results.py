"""Focused tests for parsing HY-8 result reports."""

from __future__ import annotations

import math
import shutil
import subprocess
from pathlib import Path

import pytest

from run_hy8 import (
    CulvertBarrel,
    CulvertCrossing,
    Hy8CulvertResult,
    Hy8Executable,
    Hy8Project,
    hydraulics,
    load_project_from_hy8,
)
from run_hy8.results import FlowProfile, Hy8CulvertSeries, Hy8Results, Hy8Series, parse_rst
from run_hy8.units import cfs_to_cms

MULTI_CULVERT_RST: str = """\
Culvert: 0
Dialog: Summary of Flows at Crossing - Two culverts
Headwater Elevation (m), 1.12, 5.14
Total Discharge (cms), 8.00, 30.00
Roadway Discharge (cms), 0.00, 0.00
Iterations, 7, 15

Culvert: 0
Dialog: Culvert Summary Table - Culvert 1
Culvert Discharge (cms), 7.98, 28.85
Inlet Control Depth(m), 0.92, 4.94
Outlet Control Depth(m), 0.64, 4.00
Flow Type, 5-S2n, 6-FFc
Outlet Velocity (m/s), 2.75, 5.67

Culvert: 1
Dialog: Culvert Summary Table - Culvert 2
Culvert Discharge (cms), 0.02, 1.15
Inlet Control Depth(m), 0.12, 3.39**
Outlet Control Depth(m), 0.0*, 4.14
Flow Type, 1-S2n, 6-FFc
Outlet Velocity (m/s), 1.06, 4.06

Culvert: 0
Dialog: Water Surface Profile Table - Culvert 1
Length Full (m), 0.00, 25.00
Length Free (m) , 25.00, 0.00

Culvert: 1
Dialog: Water Surface Profile Table - Culvert 2
Length Full (m), 0.00, 29.52
Length Free (m) , 29.50, 0.00

EndCrossing
"""


def test_parse_rst_exposes_diagnostics_for_each_culvert(tmp_path: Path) -> None:
    rst_path: Path = tmp_path / "multi.rst"
    rst_path.write_text(MULTI_CULVERT_RST, encoding="utf-8")

    parsed: dict[str, Hy8Series] = parse_rst(rst_path)
    crossing: Hy8Series = parsed["Two culverts"]
    culverts: list[Hy8CulvertSeries] = crossing["culverts"]

    assert crossing["flow"] == [8.0, 30.0]
    assert crossing["headwater"] == [1.12, 5.14]
    assert len(culverts) == 2
    assert culverts[0]["name"] == "Culvert 1"
    assert culverts[0]["inlet_control_depth"] == [0.92, 4.94]
    assert culverts[0]["full_length"] == [0.0, 25.0]
    assert culverts[0]["free_length"] == [25.0, 0.0]
    assert culverts[1]["index"] == 1
    assert culverts[1]["outlet_control_depth"] == [0.0, 4.14]
    assert culverts[1]["outlet_control_depth_qualifier"] == ["*", ""]
    assert culverts[1]["inlet_control_depth_qualifier"] == ["", "**"]


def test_hy8_results_adds_per_flow_culvert_diagnostics(tmp_path: Path) -> None:
    rst_path: Path = tmp_path / "multi.rst"
    rst_path.write_text(MULTI_CULVERT_RST, encoding="utf-8")
    crossing: Hy8Series = parse_rst(rst_path)["Two culverts"]

    rows = Hy8Results(crossing).rows

    assert len(rows) == 2
    assert len(rows[0].culverts) == 2
    assert isinstance(rows[0].culverts[0], Hy8CulvertResult)
    assert rows[0].culverts[0].discharge == pytest.approx(7.98)
    assert rows[0].culverts[0].free_length == pytest.approx(25.0)
    assert rows[0].culverts[1].outlet_control_depth == pytest.approx(0.0)
    assert rows[0].culverts[1].outlet_control_depth_qualifier == "*"
    assert rows[1].culverts[1].inlet_control_depth == pytest.approx(3.39)
    assert rows[1].culverts[1].inlet_control_depth_qualifier == "**"
    assert rows[1].culverts[1].full_length == pytest.approx(29.52)


def test_missing_culvert_columns_are_nan(tmp_path: Path) -> None:
    rst_path: Path = tmp_path / "partial.rst"
    rst_path.write_text(
        MULTI_CULVERT_RST.replace("Length Full (m), 0.00, 29.52", "Length Full (m), 0.00"),
        encoding="utf-8",
    )

    row = Hy8Results(parse_rst(rst_path)["Two culverts"]).rows[1]

    assert math.isnan(row.culverts[1].full_length)


def test_rst_diagnostics_accept_english_unit_labels(tmp_path: Path) -> None:
    rst_path: Path = tmp_path / "english.rst"
    english_report: str = MULTI_CULVERT_RST.replace("(cms)", "(cfs)").replace("(m/s)", "(ft/s)").replace("(m)", "(ft)")
    rst_path.write_text(english_report, encoding="utf-8")

    row = Hy8Results(parse_rst(rst_path)["Two culverts"]).rows[0]

    assert row.flow == pytest.approx(8.0 * 0.028316846592)
    assert row.culverts[0].inlet_control_depth == pytest.approx(0.92 * 0.3048)
    assert row.culverts[0].free_length == pytest.approx(25.0 * 0.3048)


def test_duplicate_summary_cannot_erase_roadway_discharge(tmp_path: Path) -> None:
    report = tmp_path / "duplicate.rst"
    summary = "Dialog: Summary of Flows at Crossing - A\nTotal Discharge (cms), 2.00\n"
    report.write_text("".join(f"{summary}Roadway Discharge (cms), {q}\n" for q in (1, 0)), encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate HY-8 crossing summary"):
        parse_rst(report)


@pytest.mark.parametrize("head", [math.nan, math.inf, -math.inf])
def test_required_headwater_must_be_finite(head: float) -> None:
    results = Hy8Results({"flow": [1.0], "headwater": [head]})
    with pytest.raises(ValueError, match="non-finite"):
        results.require_flow(1.0)


def test_require_flow_rejects_missing_ambiguous_and_reused_rows() -> None:
    results = Hy8Results({"flow": [1.0, 1.01], "headwater": [2.0, 3.0]})
    assert results.require_flow(0.995) is results.rows[0]
    assert results.require_flows([1.011, 1.002]) == list(reversed(results.rows))
    with pytest.raises(ValueError, match="found 0"):
        results.require_flow(10.0)
    with pytest.raises(ValueError, match="found 2"):
        results.require_flow(1.005)
    with pytest.raises(ValueError, match="same HY-8 report row"):
        results.require_flows([0.999, 1.001])


def test_english_matching_uses_half_cfs_report_increment(tmp_path: Path) -> None:
    report = tmp_path / "english.rst"
    report.write_text(
        "Dialog: Summary of Flows at Crossing - A\nTotal Discharge (cfs), 100, 100.10\n"
        "Headwater Elevation (ft), 10, 11\n",
        encoding="utf-8",
    )
    profile = FlowProfile(flow=cfs_to_cms(100), headwater_to_depth_ratio=1.5)
    results = Hy8Results(parse_rst(report)["A"], [profile])
    assert results.require_flow(cfs_to_cms(100.005)).headwater_to_depth_ratio == 1.5
    assert math.isnan(results.rows[1].headwater_to_depth_ratio)
    with pytest.raises(ValueError, match="found 0"):
        results.require_flow(cfs_to_cms(100.006))


def test_ambiguous_optional_profiles_are_left_unassigned() -> None:
    profile = FlowProfile(flow=1.005, headwater_to_depth_ratio=1.5)
    results = Hy8Results({"flow": [1.0, 1.01]}, [profile])
    assert all(math.isnan(row.headwater_to_depth_ratio) for row in results.rows)
    results = Hy8Results({"flow": [1.0]}, [profile, profile])
    assert math.isnan(results.rows[0].headwater_to_depth_ratio)


_RETAINED = Path(__file__).parents[1] / "reference_docs/validation/2026-11-09-inverse-resolution/wheel"


class _ReplayExecutable(Hy8Executable):
    """Replay retained HY-8 output only for matching trial inputs."""

    def __init__(self, directory: str = "") -> None:
        self.exe_path = Path("unused.exe")
        self.reports = iter(sorted((_RETAINED / directory).glob("*.rst")))

    def open_run_save(self, hy8_file: Path, *, check: bool = True) -> subprocess.CompletedProcess[str]:
        del check
        report = next(self.reports)
        expected = load_project_from_hy8(report.with_suffix(".hy8")).crossings[0]
        actual = load_project_from_hy8(hy8_file).crossings[0]
        assert actual.flow.sequence() == pytest.approx(expected.flow.sequence(), abs=1e-7)
        for suffix in (".rst", ".rsql"):
            shutil.copyfile(report.with_suffix(suffix), hy8_file.with_suffix(suffix))
        return subprocess.CompletedProcess([], 0, stdout="", stderr="")


def test_replay_retained_native_forward_and_inverse_reports(tmp_path: Path) -> None:
    project = load_project_from_hy8(_RETAINED / "input.hy8")
    crossing = project.crossings[0]
    for q, head in [(0.05, 43.56), (0.1, 43.56), (0.149540795, 43.56), (0.2, 43.57)]:
        result = crossing.hw_from_q(q, project=project, hy8=_ReplayExecutable(f"q-{q}"), workspace=tmp_path)
        assert (result.computed_flow, result.computed_headwater) == (round(q, 2), head)
    with pytest.raises(hydraulics.FlowSearchError, match="report resolution"):
        crossing.q_from_hw(43.5636, q_hint=1, project=project, hy8=_ReplayExecutable("inverse"), workspace=tmp_path)
    result = crossing.q_from_hw(
        43.82, q_hint=1, project=project, hy8=_ReplayExecutable("well-inverse"), workspace=tmp_path
    )
    assert (result.computed_flow, result.computed_headwater) == (1.0, 43.82)


def test_project_preserves_literal_duplicate_suffix(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def fake_run(**_kwargs: object) -> Hy8Results:
        return Hy8Results({"flow": [1.0], "headwater": [10.0]})

    monkeypatch.setattr(hydraulics, "_write_and_run", fake_run)
    project = Hy8Project(crossings=[CulvertCrossing(name=name) for name in ("A", "A", "A (duplicate #2)")])
    results = project.hw_from_q(1.0, hy8=_ReplayExecutable(), workspace=tmp_path)
    assert list(results) == ["A", "A (duplicate #3)", "A (duplicate #2)"]


def test_inverse_separates_trials_with_same_rounded_discharge(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    batches: list[list[float]] = []

    def fake_run(**kwargs: object) -> Hy8Results:
        project = kwargs["project"]
        assert isinstance(project, Hy8Project)
        flows = project.crossings[0].flow.sequence()
        batches.append(flows)
        return Hy8Results({"flow": [round(q, 2) for q in flows], "headwater": [100 * q for q in flows]})

    monkeypatch.setattr(hydraulics, "_write_and_run", fake_run)
    monkeypatch.setattr(hydraulics._FlowSearch, "initial_candidates", lambda _self: [0.999, 1.0, 1.001])
    crossing = CulvertCrossing(name="Synthetic", culverts=[CulvertBarrel()])
    result = crossing.q_from_hw(100, hy8=_ReplayExecutable(), workspace=tmp_path)
    assert result.computed_headwater == 100.0
    assert batches == [[0.999], [1.0], [1.001]]


@pytest.mark.parametrize(
    ("original", "incompatible"),
    [
        ("Total Discharge (cms), 8.00, 30.00", "Total Discharge (ft), nan, nan"),
        ("Roadway Discharge (cms), 0.00, 0.00", "Roadway Discharge (L/s), 0.00, 0.00"),
        ("Headwater Elevation (m), 1.12, 5.14", "Headwater Elevation (cfs), 1.12, 5.14"),
        ("Culvert Discharge (cms), 7.98, 28.85", "Culvert Discharge (m/s), 7.98, 28.85"),
        ("Inlet Control Depth(m), 0.92, 4.94", "Inlet Control Depth(ft/s), 0.92, 4.94"),
        ("Outlet Velocity (m/s), 2.75, 5.67", "Outlet Velocity (m), 2.75, 5.67"),
        ("Length Full (m), 0.00, 25.00", "Length Full (mm), 0.00, 25.00"),
    ],
)
def test_rst_rejects_incompatible_or_unsupported_explicit_units(
    tmp_path: Path, original: str, incompatible: str
) -> None:
    report = tmp_path / "incompatible.rst"
    changed = MULTI_CULVERT_RST.replace(original, incompatible)
    assert changed != MULTI_CULVERT_RST
    report.write_text(changed, encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported or incompatible HY-8 report unit"):
        parse_rst(report)


def test_rst_bare_legacy_depth_label_retains_compatibility(tmp_path: Path) -> None:
    report = tmp_path / "unlabelled.rst"
    report.write_text(MULTI_CULVERT_RST.replace("Inlet Control Depth(m)", "Inlet Control Depth"), encoding="utf-8")
    row = Hy8Results(parse_rst(report)["Two culverts"]).rows[0]
    assert row.culverts[0].inlet_control_depth == pytest.approx(0.92)
