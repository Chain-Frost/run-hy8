"""Targeted validation coverage for the run_hy8 domain model."""

from __future__ import annotations

from pathlib import Path

import pytest

from run_hy8 import TailwaterType, UnitSystem, validate_flow_range_precision
from run_hy8.classes_references import ValidationError
from run_hy8.models import FlowDefinition, FlowMethod, Hy8Project
from run_hy8.writer import Hy8FileWriter

from .sample_data import build_sample_project


def test_tailwater_must_be_constant(tmp_path: Path) -> None:
    project: Hy8Project = build_sample_project()
    project.crossings[0].tailwater.tw_type = TailwaterType.RECTANGULAR

    errors: list[str] = project.crossings[0].validate("Sample Crossing: ")
    assert any("not supported" in message for message in errors)

    with pytest.raises(ValueError, match="Tailwater type"):
        Hy8FileWriter(project=project).write(tmp_path / "invalid.hy8")


def test_submerged_tailwater_is_valid() -> None:
    project: Hy8Project = build_sample_project()
    project.crossings[0].tailwater.constant_elevation = 102.5  # higher than crest (101.5)
    errors: list[str] = project.crossings[0].validate("Sample Crossing: ")
    assert errors == []


def test_assert_valid_only_raises_for_invalid_models() -> None:
    project: Hy8Project = build_sample_project()
    project.assert_valid()

    project.crossings.clear()
    with pytest.raises(ValidationError, match="At least one crossing"):
        project.assert_valid()


def test_user_defined_flows_must_increase() -> None:
    flow = FlowDefinition(method=FlowMethod.USER_DEFINED, user_values=[10.0, 5.0])
    errors: list[str] = flow.validate("Flow: ")
    assert any("increasing" in message for message in errors)


def test_user_defined_flows_require_at_least_one_value() -> None:
    flow = FlowDefinition(method=FlowMethod.USER_DEFINED, user_values=[])
    errors: list[str] = flow.validate("Flow: ")
    assert any("at least one" in message for message in errors)


def test_single_user_defined_flow_is_allowed() -> None:
    flow = FlowDefinition(method=FlowMethod.USER_DEFINED, user_values=[10.0])
    assert flow.validate("Flow: ") == []


def test_min_design_max_requires_three_flows() -> None:
    flow = FlowDefinition(method=FlowMethod.MIN_DESIGN_MAX, user_values=[1.0, 2.0])
    errors: list[str] = flow.validate("Flow: ")
    assert any("exactly three flows" in message for message in errors)


def test_flow_range_uses_authored_units_and_six_decimal_cfs_precision() -> None:
    bounds = (0.0, 2e-7, 4e-7)
    validate_flow_range_precision(*bounds, units=UnitSystem.SI)
    with pytest.raises(ValueError, match="six-decimal cfs"):
        validate_flow_range_precision(*bounds, units=UnitSystem.ENGLISH)
    with pytest.raises(ValueError, match="six-decimal cfs"):
        validate_flow_range_precision(-0.0, 1e-8, 2e-8)
    with pytest.raises(ValueError, match="six-decimal cfs"):
        validate_flow_range_precision(1e306, 2e306, 8e306)


@pytest.mark.parametrize("units", [UnitSystem.ENGLISH, UnitSystem.SI])
def test_writer_rejects_collapsed_native_range_before_replacement(tmp_path: Path, units: UnitSystem) -> None:
    project = build_sample_project()
    project.units = units
    project.display_units = UnitSystem.ENGLISH if units is UnitSystem.SI else UnitSystem.SI
    output = Hy8FileWriter(project).write(tmp_path / "project.hy8")
    expected = output.read_bytes()
    project.crossings[0].flow.set_min_design_max(0.0, 1e-9, 2e-9)
    assert project.validate() == []

    writer = Hy8FileWriter(project)
    with pytest.raises(ValueError, match=r"Crossing #1 .* six-decimal cfs"):
        writer.validate()
    with pytest.raises(ValueError, match=r"Crossing #1 .* six-decimal cfs"):
        writer.write(output)
    assert output.read_bytes() == expected
