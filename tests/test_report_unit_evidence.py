"""Regression coverage for optional source-level unit evidence."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from run_hy8 import (
    ParsedReport,
    ReportUnitEvidence,
    parse_rsql,
    parse_rsql_with_units,
    parse_rst,
    parse_rst_with_units,
)
from run_hy8.units import CFS_TO_CMS, FT_TO_METRES

from .test_results import MULTI_CULVERT_RST


def test_rst_units_retain_source_context_without_changing_data(tmp_path: Path) -> None:
    path = tmp_path / "mixed.rst"
    # Distinguish two culverts, two crossings and two table types. Preserve
    # original source spelling even when the conversion token is normalized.
    report = MULTI_CULVERT_RST.replace("(cms)", "( CFS )").replace("(m)", "(ft)")
    report = report.replace("Outlet Velocity (m/s), 1.06", "Outlet Velocity (ft/s), 1.06")
    report += "\nDialog: Summary of Flows at Crossing - Other\nTotal Discharge (cms), 1\n"
    path.write_text(report, encoding="utf-8")

    parsed = parse_rst_with_units(path)
    assert isinstance(parsed, ParsedReport)
    assert parsed.source_path == path
    assert parsed.source_format == "rst"
    assert parsed.format_contract == "HY-8 v8"
    assert parsed.data == parse_rst(path)
    evidence = {(item.crossing, item.table, item.culvert_index, item.field): item for item in parsed.unit_evidence}
    assert len(evidence) == len(parsed.unit_evidence) == 16

    flow = evidence["Two culverts", "crossing", None, "flow"]
    assert flow == ReportUnitEvidence(
        crossing="Two culverts",
        table="crossing",
        culvert_index=None,
        field="flow",
        source_label="Total Discharge ( CFS )",
        declared_unit=" CFS ",
        source_unit="ft3/s",
        effective_unit="m3/s",
        basis="declared",
        factor=CFS_TO_CMS,
    )
    assert parsed.data["Two culverts"]["flow"] == pytest.approx([8 * flow.factor, 30 * flow.factor])
    assert parsed.data["Two culverts"]["flow_tolerance_si"] == pytest.approx(0.005 * flow.factor)
    assert evidence["Two culverts", "culvert", 0, "outlet_velocity"].source_unit == "m/s"
    velocity = evidence["Two culverts", "culvert", 1, "outlet_velocity"]
    assert velocity.source_unit == "ft/s"
    assert velocity.effective_unit == "m/s"
    assert velocity.factor == FT_TO_METRES
    assert evidence["Two culverts", "profile", 0, "full_length"].source_unit == "ft"
    assert evidence["Two culverts", "profile", 1, "free_length"].declared_unit == "ft"
    assert evidence["Other", "crossing", None, "flow"].source_unit == "m3/s"


def test_rst_equivalent_english_and_si_values(tmp_path: Path) -> None:
    english = tmp_path / "english.rst"
    metric = tmp_path / "metric.rst"
    heading = "Dialog: Summary of Flows at Crossing - A\n"
    english.write_text(heading + "Total Discharge (cfs), 1\nHeadwater Elevation (ft), 10\n", encoding="utf-8")
    metric.write_text(
        heading + f"Total Discharge (cms), {CFS_TO_CMS}\nHeadwater Elevation (m), {10 * FT_TO_METRES}\n",
        encoding="utf-8",
    )
    en = parse_rst_with_units(english)
    si = parse_rst_with_units(metric)
    assert en.data["A"]["flow"] == pytest.approx(si.data["A"]["flow"])
    assert en.data["A"]["headwater"] == pytest.approx(si.data["A"]["headwater"])
    assert en.data["A"]["flow_tolerance_si"] == pytest.approx(si.data["A"]["flow_tolerance_si"] * CFS_TO_CMS)
    assert [item.effective_unit for item in en.unit_evidence] == [item.effective_unit for item in si.unit_evidence]
    assert [item.source_unit for item in en.unit_evidence] == ["ft3/s", "ft"]
    assert [item.source_unit for item in si.unit_evidence] == ["m3/s", "m"]


def test_rst_unknown_and_last_occurrence_match_retained_field(tmp_path: Path) -> None:
    path = tmp_path / "repeat.rst"
    path.write_text(
        "Dialog: Summary of Flows at Crossing - A\nTotal Discharge (cms), 1\n"
        "Culvert: 0\nDialog: Culvert Summary Table - One\n"
        "Culvert Discharge (cfs), 50\nCulvert Discharge, 1\n"
        "Inlet Control Depth (m), 0.2\nInlet Control Depth (ft), 1\n"
        "Some unknown metric (s), 10\n",
        encoding="utf-8",
    )
    parsed = parse_rst_with_units(path)
    assert parsed.data == parse_rst(path)
    evidence = {item.field: item for item in parsed.unit_evidence}
    assert len(evidence) == len(parsed.unit_evidence) == 3
    unknown = evidence["discharge"]
    assert unknown.source_label == "Culvert Discharge"
    assert unknown.declared_unit is None
    assert unknown.source_unit is None
    assert unknown.basis == "legacy_unlabelled"
    assert unknown.effective_unit == "m3/s"
    assert unknown.factor == 1.0
    depth = evidence["inlet_control_depth"]
    assert depth.declared_unit == "ft"
    assert depth.factor == FT_TO_METRES
    culvert = parsed.data["A"]["culverts"][0]
    assert culvert["discharge"] == [1]
    assert culvert["inlet_control_depth"] == pytest.approx([FT_TO_METRES])


@pytest.mark.parametrize("declaration", ["ft", "L/s", "", "m/s"])
def test_rst_unit_evidence_still_rejects_incompatible_declarations(tmp_path: Path, declaration: str) -> None:
    path = tmp_path / "bad.rst"
    path.write_text(
        f"Dialog: Summary of Flows at Crossing - A\nTotal Discharge ({declaration}), nan\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Unsupported or incompatible HY-8 report unit"):
        parse_rst_with_units(path)
    with pytest.raises(ValueError, match="Unsupported or incompatible HY-8 report unit"):
        parse_rst(path)


def test_rsql_evidence_from_present_completed_fields_only(tmp_path: Path) -> None:
    path = tmp_path / "profiles.rsql"
    path.write_text(
        "Crossing: A\nFlowProfileName: 1\nFlowProfileFlow: 1\nHeadwaterToDepth: 2\nOther: 7\nEndFlowProfile\n"
        "FlowProfileName: 2\nFlowProfileFlow: 10\nHeadwaterToDepth: not finite\nEndFlowProfile\n"
        "Crossing: B\nFlowProfileName: 1\nFlowProfileFlow: 2\nEndFlowProfile\n"
        "Crossing: C\nFlowProfileName: unfinished\nFlowProfileFlow: 5\nHeadwaterToDepth: 1\n",
        encoding="utf-8",
    )
    parsed = parse_rsql_with_units(path)
    legacy = parse_rsql(path)
    assert parsed.source_format == "rsql"
    assert parsed.source_path == path
    assert parsed.format_contract == "HY-8 v8"
    assert parsed.data.keys() == legacy.keys() == {"A", "B"}
    assert parsed.data["A"][0] == legacy["A"][0]
    assert parsed.data["A"][1].raw_fields == legacy["A"][1].raw_fields
    assert math.isnan(parsed.data["A"][1].headwater_to_depth_ratio)
    assert math.isnan(legacy["A"][1].headwater_to_depth_ratio)
    assert parsed.data["A"][1].flow == legacy["A"][1].flow == pytest.approx(10 * CFS_TO_CMS)
    assert len(parsed.unit_evidence) == 3
    evidence = {(item.crossing, item.field): item for item in parsed.unit_evidence}
    flow = evidence["A", "flow"]
    assert flow.source_label == "FlowProfileFlow"
    assert flow.declared_unit is None
    assert flow.source_unit == "ft3/s"
    assert flow.effective_unit == "m3/s"
    assert flow.factor == CFS_TO_CMS
    assert flow.basis == "format_contract"
    assert flow.culvert_index is None
    ratio = evidence["A", "headwater_to_depth_ratio"]
    assert ratio.source_label == "HeadwaterToDepth"
    assert ratio.source_unit == ratio.effective_unit == "1"
    assert ratio.basis == "format_contract"
    assert ratio.declared_unit is None
    assert ratio.factor == 1.0
    assert evidence["B", "flow"].source_unit == "ft3/s"


def test_missing_rsql_has_no_unit_evidence(tmp_path: Path) -> None:
    parsed = parse_rsql_with_units(tmp_path / "absent.rsql")
    assert parsed.data == {}
    assert parsed.unit_evidence == ()


def test_retained_native_report_source_evidence() -> None:
    root = Path(__file__).resolve().parents[1] / "reference_docs" / "validation"
    rst_paths = sorted(root.rglob("*.rst"))
    rsql_paths = sorted(root.rglob("*.rsql"))
    assert rst_paths
    assert rsql_paths
    for path in rst_paths:
        parsed = parse_rst_with_units(path)
        assert parsed.data == parse_rst(path)
        assert parsed.unit_evidence
        assert all(item.basis == "declared" for item in parsed.unit_evidence)
    for path in rsql_paths:
        parsed = parse_rsql_with_units(path)
        original = parse_rsql(path)
        assert parsed.data == original
        assert parsed.unit_evidence
        assert all(item.basis == "format_contract" and item.declared_unit is None for item in parsed.unit_evidence)
