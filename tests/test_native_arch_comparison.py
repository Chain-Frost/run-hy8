"""Portable synthetic regressions for future native arch comparisons."""

from __future__ import annotations

import copy
import json
import subprocess
from pathlib import Path

import pytest

from scripts import compare_native_arch_cases as comparison


def _report(case: str) -> str:
    return (
        f"Dialog: Summary of Flows at Crossing - {case}\n"
        "Total Discharge (cms), 0.05, 0.10, 0.20\n"
        "Headwater Elevation (m), 10.12, 10.24, 10.48\n"
        "Roadway Discharge (cms), 0.00, 0.00, 0.00\n"
        "Culvert: 0\n"
        "Dialog: Culvert Summary Table - Barrel\n"
        "Culvert Discharge (cms), 0.05, 0.10, 0.20\n"
        "Outlet Velocity (m/s), 0.76, 1.29, 1.96\n"
        "Flow Type, 1-S2n, 1-S2n, 1-S2n\n"
    )


class SyntheticExecutor:
    def __init__(self, exe_path: Path, report: str | None, returncode: int = 0) -> None:
        self.exe_path = exe_path
        self.report = report
        self.returncode = returncode
        self.calls: list[Path] = []

    def open_run_save(self, hy8_file: Path, *, check: bool = True) -> subprocess.CompletedProcess[str]:
        assert not check
        self.calls.append(hy8_file)
        rst = hy8_file.with_suffix(".rst")
        assert not rst.exists()
        if self.report is not None:
            rst.write_text(self.report, encoding="utf-8")
        return subprocess.CompletedProcess([str(self.exe_path), "-OpenRunSave", str(hy8_file)], self.returncode, "", "")


@pytest.fixture
def seed() -> dict:
    return comparison.prepare((comparison.CASES[0],))["pipe-arch-concrete"]


def _write_evidence(folder: Path, case_id: str, plan: dict) -> dict:
    folder.mkdir(parents=True)
    files = {
        "gui.hy8": f'HY8PROJECTFILE80\nSTARTCROSSING "{case_id}"\nSTARTCULVERT "Barrel"\nENDPROJECTFILE\n',
        "gui.txt": "Synthetic GUI review for portable regression.",
        "reference.txt": "Synthetic independent reference evidence for portable regression.",
        # Fixture for the stale-output test. The executor only sees a disposable copy of gui.hy8.
        "gui.rst": _report(case_id),
    }
    for filename, text in files.items():
        (folder / filename).write_text(text, encoding="utf-8")
    manifest = copy.deepcopy(plan["manifest_template"])
    settings = {
        "inlet_configuration": "Representative reviewed straight inlet",
        "manning_n_top": 0.012,
        "manning_n_bottom": 0.012,
        "section_geometry": "Synthetic shape input for the test",
        "datum": "Comparison local elevation datum",
        "additional_settings": "Review of all other GUI settings",
    }
    manifest["gui"].update(
        author="GUI reviewer",
        evidence="gui.txt",
        evidence_sha256=comparison._sha256(folder / "gui.txt"),
        project_sha256=comparison._sha256(folder / "gui.hy8"),
        review="Confirmed GUI and catalogue row",
    )
    manifest["reference"].update(
        author="Independent test",
        method="Synthetic crossing calculation",
        version="1.0",
        evidence="reference.txt",
        evidence_sha256=comparison._sha256(folder / "reference.txt"),
        comparison_basis="Matched flow, conditions and metrics",
        tolerance_basis="Report precision",
        absolute_tolerances=dict.fromkeys(comparison.METRIC_UNITS, 0.01),
    )
    for role in ("gui", "reference"):
        manifest[role]["inputs"].update(settings)
    for row, headwater, velocity in zip(
        manifest["reference"]["rows"], (10.12, 10.24, 10.48), (0.76, 1.29, 1.96), strict=True
    ):
        row.update(
            headwater_elevation=headwater,
            barrel_discharge=row["flow_m3_s"],
            outlet_velocity=velocity,
            roadway_discharge=0.0,
        )
    _write_manifest(folder, manifest)
    return manifest


def _write_manifest(folder: Path, manifest: dict) -> None:
    (folder / "case.json").write_text(json.dumps(manifest), encoding="utf-8")


def test_prepares_six_families_and_reconciles_distinct_catalogue_rows() -> None:
    cases = comparison.prepare()
    assert {case["shape"] for case in cases.values()} == {
        "Arch, Open Bottom",
        "Concrete Open-Bottom Arch",
        "High-Profile Arch",
        "Low-Profile Arch",
        "Metal Box",
        "Pipe Arch",
    }
    plate = cases["pipe-arch-steel-plate"]
    assert plate["inputs"]["row_index_zero_based"] == 17
    first, second = cases["pipe-arch-73x55-c1"], cases["pipe-arch-73x55-c2"]
    assert first["parameters_native"]["Span"] == second["parameters_native"]["Span"] == 73.0
    assert first["parameters_native"]["Rise"] == second["parameters_native"]["Rise"] == 55.0
    assert first["parameters_native"]["B"] != second["parameters_native"]["B"]
    assert first["inputs"]["table_path"] != second["inputs"]["table_path"]
    row_three = cases["high-profile-19-ft-bottom"]
    row_five = cases["high-profile-20-ft-bottom"]
    assert row_three["parameters_native"]["Max Span 2"] == 10
    assert row_five["parameters_native"]["Max Span 2"] == 11
    assert row_three["nominal_dimensions_m"]["bottom_span"] == pytest.approx(19 * 0.3048 + 10 * 0.0254)
    assert row_five["nominal_dimensions_m"]["bottom_span"] == pytest.approx(20 * 0.3048)


@pytest.mark.parametrize(
    ("mutation", "pattern"),
    [
        ("zero", "barrel discharge must be positive"),
        ("unbalanced", "flow partition does not balance"),
        ("missing", "fresh nonempty RST"),
        ("unitless", "explicit SI report units"),
        ("duplicate", "found 2"),
        ("missing_velocity", "outlet_velocity"),
        ("overtopping", "roadway discharge is unexpected"),
    ],
)
def test_rejects_invalid_native_evidence(tmp_path: Path, seed: dict, mutation: str, pattern: str) -> None:
    case_id = seed["inputs"]["case_id"]
    path = tmp_path / "native.hy8"
    report = _report(case_id)
    replacements = {
        "zero": ("Culvert Discharge (cms), 0.05", "Culvert Discharge (cms), 0.00"),
        "unbalanced": ("Culvert Discharge (cms), 0.05", "Culvert Discharge (cms), 0.01"),
        "unitless": ("Culvert Discharge (cms)", "Culvert Discharge"),
        "duplicate": ("Total Discharge (cms), 0.05, 0.10", "Total Discharge (cms), 0.05, 0.05"),
        "missing_velocity": ("1.96", ""),
        "overtopping": ("Roadway Discharge (cms), 0.00", "Roadway Discharge (cms), 0.02"),
    }
    if mutation != "missing":
        before, after = replacements[mutation]
        path.with_suffix(".rst").write_text(report.replace(before, after), encoding="utf-8")
    with pytest.raises(ValueError, match=pattern):
        comparison._read_native_results(path, seed)


@pytest.mark.parametrize(
    ("mutation", "pattern"),
    [
        ("changed_inputs", "Reference inputs must match"),
        ("absent_reference", "reference provenance"),
        ("no_basis", "comparison_basis"),
        ("wrong_hash", "SHA-256 mismatch"),
        ("same_artifact", "must be distinct"),
        ("wrong_flow", "flows must exactly match"),
    ],
)
def test_requires_matched_reference_before_execution(tmp_path: Path, seed: dict, mutation: str, pattern: str) -> None:
    case_id = seed["inputs"]["case_id"]
    inputs = tmp_path / "evidence"
    output = tmp_path / "run"
    output.mkdir()
    manifest = _write_evidence(inputs, case_id, seed)
    if mutation == "changed_inputs":
        manifest["reference"]["inputs"]["manning_n_top"] = 0.013
    elif mutation == "absent_reference":
        del manifest["reference"]
    elif mutation == "no_basis":
        manifest["reference"]["comparison_basis"] = ""
    elif mutation == "wrong_hash":
        manifest["reference"]["evidence_sha256"] = "0" * 64
    elif mutation == "same_artifact":
        manifest["reference"]["evidence_sha256"] = manifest["gui"]["evidence_sha256"]
    else:
        manifest["reference"]["rows"][0]["flow_m3_s"] = 0.03
    _write_manifest(inputs, manifest)
    executor = SyntheticExecutor(tmp_path / "HY864.exe", _report(case_id))
    with pytest.raises(ValueError, match=pattern):
        comparison._run_case(seed, inputs, output, executor, {})
    assert executor.calls == []


@pytest.mark.parametrize(
    ("result", "status", "exit_code"),
    [
        ("matched", "matched", 0),
        ("discrepancy", "discrepancy", 1),
        ("missing", "native_run_failed", 1),
        ("nonzero", "native_run_failed", 1),
    ],
)
def test_records_discrepancies_and_fresh_native_provenance(
    tmp_path: Path, seed: dict, monkeypatch: pytest.MonkeyPatch, result: str, status: str, exit_code: int
) -> None:
    case_id = seed["inputs"]["case_id"]
    evidence, output = tmp_path / "evidence", tmp_path / "output"
    _write_evidence(evidence / case_id, case_id, seed)
    exe = tmp_path / "HY864.exe"
    exe.write_bytes(b"Synthetic executable identity")
    shape_db = tmp_path / "ShapeDB.dat"
    shape_db.write_bytes(b"Synthetic ShapeDB identity")
    monkeypatch.setattr(comparison, "ARCH_BOX_CATALOGUE_SOURCE_SHA256", comparison._sha256(shape_db))
    report = _report(case_id)
    if result == "discrepancy":
        report = report.replace("10.24", "10.30")
    executor = SyntheticExecutor(exe, None if result == "missing" else report, 2 if result == "nonzero" else 0)

    assert comparison.run({case_id: seed}, evidence, output, executor, exe_version=comparison.HY8_VERSION) == exit_code
    assert executor.calls == [output / case_id / "native.hy8"]
    comparison_result = json.loads((output / "comparison.json").read_text(encoding="utf-8"))
    actual = comparison_result["cases"][case_id]
    assert actual["status"] == status
    assert comparison_result["provenance"]["hy8_exe_sha256"] == comparison._sha256(exe)
    assert comparison_result["provenance"]["hy8_exe_file_version"] == comparison.HY8_VERSION
    artifacts = actual["artifacts_sha256"]
    assert (output / case_id / "gui-original.hy8").read_bytes() == (evidence / case_id / "gui.hy8").read_bytes()
    assert {
        "gui-evidence.txt",
        "reference-evidence.txt",
        "gui-original.hy8",
        "native.hy8",
        "case.json",
    } <= artifacts.keys()
    assert ("native.rst" in artifacts) == (result != "missing")
    assert actual["process"]["returncode"] == executor.returncode
    if result in {"matched", "discrepancy"}:
        assert len(actual["discrepancies"]) == 12
        failures = [row for row in actual["discrepancies"] if row["status"] == "outside_tolerance"]
        if result == "discrepancy":
            assert len(failures) == 1
            assert failures[0]["native_minus_reference"] == pytest.approx(0.06)
            assert failures[0]["flow_m3_s"] == 0.10
        else:
            assert failures == []
    else:
        assert "discrepancies" not in actual
    with pytest.raises(FileExistsError):
        comparison.run({case_id: seed}, evidence, output, executor, exe_version=comparison.HY8_VERSION)
    assert len(executor.calls) == 1


def test_windows_version_query_passes_executable_path_as_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    executable = tmp_path / "Path with spaces & quotes'" / "HY864.exe"
    monkeypatch.setattr(comparison.shutil, "which", lambda name: name)

    def query(command: list[str], **options: object) -> subprocess.CompletedProcess[str]:
        assert command[:4] == ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command"]
        assert str(executable) not in command[4]
        assert options["env"]["RUN_HY8_ARCH_COMPARISON_EXE"] == str(executable)
        return subprocess.CompletedProcess(command, 0, "8.0.1.2\n", "")

    monkeypatch.setattr(comparison.subprocess, "run", query)
    assert comparison._windows_file_version(executable) == "8.0.1.2"


def test_refuses_wrong_executable_version_before_analysis(tmp_path: Path, seed: dict) -> None:
    case_id = seed["inputs"]["case_id"]
    output = tmp_path / "output"
    executor = SyntheticExecutor(tmp_path / "HY864.exe", _report(case_id))
    with pytest.raises(ValueError, match="Expected HY-8 FileVersion"):
        comparison.run({case_id: seed}, tmp_path / "evidence", output, executor, exe_version="8.0.1.1")
    assert executor.calls == []
    assert not output.exists()


def test_diagnostic_matrix_covers_distinct_profiles_without_replacing_evidence(tmp_path: Path) -> None:
    plans = comparison.prepare()
    assert len(plans) == len(comparison.CASES) == 42
    assert (
        len({(item["inputs"]["table_path"], item["inputs"]["row_index_zero_based"]) for item in plans.values()}) == 42
    )
    assert sum(len(item["inputs"]["flows_m3_s"]) for item in plans.values()) == 126
    assert plans["pipe-repeat"]["inputs"]["flows_m3_s"] == [85.135, 89.616, 94.097]
    assert plans["steel-open-rise"]["inputs"]["flows_m3_s"] == [34.58, 37.873, 41.166]
    first = plans["concrete-48-low"]["nominal_dimensions_m"]
    second = plans["concrete-48-plus6"]["nominal_dimensions_m"]
    assert second["rise"] - first["rise"] == pytest.approx(0.1524)
    assert "missing_geometry" in plans["aluminum-open-empty"]["sampled_geometry_flags"]
    assert "repeated_x" in plans["pipe-repeat"]["sampled_geometry_flags"]
    destination = tmp_path / "evidence"
    comparison.write_templates(plans, destination)
    assert json.loads((destination / "arch-plan.json").read_text(encoding="utf-8")) == plans
    for case_id, plan in plans.items():
        assert (
            json.loads((destination / case_id / "case.json").read_text(encoding="utf-8")) == plan["manifest_template"]
        )
    with pytest.raises(FileExistsError):
        comparison.write_templates(plans, destination)
