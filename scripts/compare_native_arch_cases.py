"""Prepare and compare GUI-saved HY-8 arch and metal box validation cases."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from run_hy8 import Hy8Executable, Hy8Results, parse_rsql_with_units, parse_rst_with_units
from run_hy8.arch_box_catalogue import ARCH_BOX_CATALOGUE_SOURCE_SHA256
from run_hy8.shapedb_profiles import SHAPEDB_EXPORT_SHA256, extract_shapedb_profiles

CATALOGUE = ROOT / "reference_docs" / "catalogue" / "shape_catalogue.json"
HY8_VERSION = "8.0.1.2"
INLET_INVERT_M = 10.0
FLOW_BALANCE_TOLERANCE_M3_S = 0.015  # Three RST fields rounded to 0.01 cms.

METRIC_UNITS = {
    "headwater_elevation": "m",
    "barrel_discharge": "m3/s",
    "outlet_velocity": "m/s",
    "roadway_discharge": "m3/s",
}


@dataclass(frozen=True)
class Case:
    case_id: str
    shape: str
    material: str
    row: int
    flows: tuple[float, ...]
    category: int = 1
    subcategory: int = 1

    @property
    def table_path(self) -> str:
        return f"/{self.shape}/{self.material}/Categories/Category {self.category}/Sub Category {self.subcategory}"


CASES = (
    Case("pipe-arch-concrete", "Pipe Arch", "Concrete", 0, (0.05, 0.10, 0.20)),
    Case("pipe-arch-steel-plate", "Pipe Arch", "Steel Structural Plate", 17, (1.0, 3.0, 5.0)),
    Case("pipe-arch-73x55-c1", "Pipe Arch", "Steel or Aluminum", 2, (0.5, 1.0, 2.0), subcategory=3),
    Case("pipe-arch-73x55-c2", "Pipe Arch", "Steel or Aluminum", 5, (0.5, 1.0, 2.0), category=2, subcategory=3),
    Case("metal-open-bottom-arch", "Arch, Open Bottom", "Corrugated Steel", 9, (0.5, 1.0, 2.0)),
    Case("concrete-open-bottom-arch", "Concrete Open-Bottom Arch", "Concrete", 0, (0.5, 1.0, 2.0)),
    Case("high-profile-19-ft-bottom", "High-Profile Arch", "Corrugated Steel", 3, (1.0, 3.0, 5.0)),
    Case("high-profile-20-ft-bottom", "High-Profile Arch", "Corrugated Steel", 5, (1.0, 3.0, 5.0)),
    Case("low-profile-arch", "Low-Profile Arch", "Corrugated Steel", 0, (1.0, 3.0, 5.0)),
    Case("metal-box", "Metal Box", "Corrugated Aluminum", 0, (0.5, 1.0, 2.0)),
    Case("concrete-48-low", "Concrete Open-Bottom Arch", "Concrete", 0, (2.0, 10.0, 30.0), category=11),
    Case("concrete-48-plus6", "Concrete Open-Bottom Arch", "Concrete", 2, (2.0, 10.0, 30.0), category=11),
    Case("concrete-54", "Concrete Open-Bottom Arch", "Concrete", 11, (2.0, 10.0, 30.0), category=12),
    Case("concrete-60", "Concrete Open-Bottom Arch", "Concrete", 22, (2.0, 10.0, 30.0), category=13),
    Case("steel-box-small", "Metal Box", "Corrugated Steel", 0, (0.898, 3.59, 3.77)),
    Case("steel-box-large", "Metal Box", "Corrugated Steel", 135, (1.0, 5.0, 20.0)),
    Case("aluminum-box-rise", "Metal Box", "Corrugated Aluminum", 72, (17.892, 71.568, 75.146)),
    Case("aluminum-box-ledge", "Metal Box", "Corrugated Aluminum", 83, (1.0, 5.0, 10.0)),
    Case("steel-open-rise", "Arch, Open Bottom", "Corrugated Steel", 39, (34.58, 37.873, 41.166)),
    Case("steel-open-second", "Arch, Open Bottom", "Corrugated Steel", 42, (1.0, 5.0, 10.0)),
    Case("aluminum-open-second", "Arch, Open Bottom", "Corrugated Aluminum", 42, (1.0, 5.0, 10.0)),
    Case("aluminum-open-empty", "Arch, Open Bottom", "Corrugated Aluminum", 39, (1.0, 5.0, 10.0)),
    Case("steel-open-rounding", "Arch, Open Bottom", "Corrugated Steel", 0, (0.05, 0.1, 0.3)),
    Case("low-profile-ends", "Low-Profile Arch", "Corrugated Steel", 21, (1.0, 5.0, 20.0)),
    Case("high-profile-mirror", "High-Profile Arch", "Corrugated Aluminum", 3, (1.0, 3.0, 5.0)),
    Case("high-profile-base-steel", "High-Profile Arch", "Corrugated Steel", 18, (1.0, 5.0, 20.0)),
    Case("high-profile-base-aluminum", "High-Profile Arch", "Corrugated Aluminum", 18, (1.0, 5.0, 20.0)),
    Case("pipe-domain", "Pipe Arch", "Steel or Aluminum", 0, (0.03, 0.06, 0.1)),
    Case("pipe-backtrack", "Pipe Arch", "Steel or Aluminum", 1, (0.03, 0.06, 0.1)),
    Case("pipe-sidepoint", "Pipe Arch", "Steel or Aluminum", 7, (2.819, 11.838, 12.965), subcategory=3),
    Case("pipe-repeat", "Pipe Arch", "Steel Structural Plate", 22, (85.135, 89.616, 94.097), category=2),
    Case("pipe-area-excess", "Pipe Arch", "Aluminum Structural Plate", 0, (0.5, 1.0, 2.0), category=2),
    Case("al-box-21", "Metal Box", "Corrugated Aluminum", 21, (2.437, 10.235, 11.21)),
    Case("al-box-26", "Metal Box", "Corrugated Aluminum", 26, (2.965, 12.452, 13.638)),
    Case("steel-box-1", "Metal Box", "Corrugated Steel", 1, (1.424, 5.695, 5.98)),
    Case("steel-box-8", "Metal Box", "Corrugated Steel", 8, (1.028, 4.111, 4.316)),
    Case("steel-box-32", "Metal Box", "Corrugated Steel", 32, (1.493, 5.972, 6.271)),
    Case("al-plate-7", "Pipe Arch", "Aluminum Structural Plate", 7, (10.564, 11.57, 12.576)),
    Case("pipe-s1-11", "Pipe Arch", "Steel or Aluminum", 11, (1.459, 5.835, 6.127)),
    Case("pipe-s3-9", "Pipe Arch", "Steel or Aluminum", 9, (3.8, 15.96, 17.48), subcategory=3),
    Case("pipe-s3-10", "Pipe Arch", "Steel or Aluminum", 10, (4.354, 18.288, 20.03), subcategory=3),
    Case("pipe-s3-11", "Pipe Arch", "Steel or Aluminum", 11, (4.968, 20.865, 22.852), subcategory=3),
)


class Executor(Protocol):
    exe_path: Path

    def open_run_save(self, hy8_file: Path, *, check: bool = True) -> subprocess.CompletedProcess[str]: ...


def _sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _json_text(value: object) -> str:
    return json.dumps(value, ensure_ascii=True, indent=2, allow_nan=False) + "\n"


def _require(condition: bool, message: str) -> None:  # noqa: FBT001 - Condition, not a mode flag.
    if not condition:
        raise ValueError(message)


def _mapping(value: object, name: str) -> dict:
    _require(isinstance(value, dict), f"{name} must be a JSON object.")
    return value


def _content(record: dict, key: str) -> str:
    value = record.get(key)
    _require(isinstance(value, str) and bool(value.strip()), f"Provide a non-empty {key}.")
    return value


def _number(value: object, name: str, *, minimum: float = 0.0) -> float:
    _require(
        type(value) in (int, float) and math.isfinite(value) and value >= minimum,
        f"{name} must be finite and at least {minimum}.",
    )
    return float(value)


def prepare(cases: tuple[Case, ...] = CASES) -> dict[str, dict]:
    catalogue = {(row.table_path, row.row_index_zero_based): row for row in extract_shapedb_profiles(CATALOGUE)}
    plans = {}
    for case in cases:
        row = catalogue[case.table_path, case.row]
        conditions = {
            "case_id": case.case_id,
            "table_path": case.table_path,
            "row_index_zero_based": case.row,
            "crossing": case.case_id,
            "culvert": "Barrel",
            "barrels": 1,
            "flows_m3_s": list(case.flows),
            "inlet_station_m": 0.0,
            "outlet_station_m": 30.0,
            "inlet_invert_m": INLET_INVERT_M,
            "outlet_invert_m": 9.7,
            "constant_tailwater_elevation_m": 9.75,
            "flat_roadway_crest_m": 20.0,
        }
        input_template = {
            **conditions,
            "inlet_configuration": None,
            "manning_n_top": None,
            "manning_n_bottom": None,
            "section_geometry": None,
            "datum": None,
            "additional_settings": None,
        }
        plans[case.case_id] = {
            "shape": case.shape,
            "material": case.material,
            "catalogue_json_export_sha256": SHAPEDB_EXPORT_SHA256,
            "shape_db_sha256": ARCH_BOX_CATALOGUE_SOURCE_SHA256,
            "hy8_version": HY8_VERSION,
            "parameters_native": dict(row.raw_dimensions),
            "length_units_native": "in" if case.shape == "Pipe Arch" else "ft (standalone fields), in (* 2 fields)",
            "area_units_native": "ft^2",
            "nominal_dimensions_m": {
                "span_or_max_span": row.nominal_span_m,
                "rise": row.nominal_rise_m,
                "bottom_span": row.bottom_span_m,
            },
            "sampled_geometry_flags": [*row.geometry_flags, *row.reconciliation_flags],
            "geometry_source_path": row.geometry_path,
            "inputs": conditions,
            "manifest_template": {
                "gui": {
                    "author": None,
                    "version": HY8_VERSION,
                    "project_sha256": None,
                    "evidence": None,
                    "evidence_sha256": None,
                    "review": None,
                    "inputs": dict(input_template),
                },
                "reference": {
                    "author": None,
                    "method": None,
                    "version": None,
                    "evidence": None,
                    "evidence_sha256": None,
                    "comparison_basis": None,
                    "inputs": dict(input_template),
                    "units": METRIC_UNITS,
                    "absolute_tolerances": dict.fromkeys(METRIC_UNITS),
                    "tolerance_basis": None,
                    "rows": [{"flow_m3_s": flow, **dict.fromkeys(METRIC_UNITS)} for flow in case.flows],
                },
            },
        }
    return plans


def _validate_inputs(gui: dict, reference: dict, plan: dict) -> None:
    gui_inputs = _mapping(gui.get("inputs"), "GUI inputs")
    reference_inputs = _mapping(reference.get("inputs"), "reference inputs")
    for key, value in plan["inputs"].items():
        _require(gui_inputs.get(key) == value, f"GUI inputs must match the case plan for {key}.")
    _require(gui_inputs == reference_inputs, "Reference inputs must match all reviewed GUI inputs.")
    for key in ("inlet_configuration", "additional_settings", "section_geometry", "datum"):
        _content(gui_inputs, key)
    for key in ("manning_n_top", "manning_n_bottom"):
        _number(gui_inputs.get(key), key, minimum=1e-9)


def _validated_reference(reference: dict, flows: list[float]) -> tuple[dict, list[dict]]:
    _require(reference.get("units") == METRIC_UNITS, "Reference metric units must match the SI plan.")
    tolerances = _mapping(reference.get("absolute_tolerances"), "absolute_tolerances")
    _require(tolerances.keys() == METRIC_UNITS.keys(), "Provide one absolute tolerance per metric.")
    tolerances = {key: _number(tolerances[key], f"{key} tolerance") for key in METRIC_UNITS}
    rows = reference.get("rows")
    _require(isinstance(rows, list) and len(rows) == len(flows), "Provide one reference row per requested flow.")
    for value, flow in zip(rows, flows, strict=True):
        row = _mapping(value, "reference row")
        _require(row.get("flow_m3_s") == flow, "Reference flows must exactly match the case plan in order.")
        metrics = {key: _number(row.get(key), key) for key in METRIC_UNITS}
        _validate_metrics(flow, metrics, "Reference")
    return tolerances, rows


def _artifact(directory: Path, name: str, digest: str, destination: Path) -> str:
    relative = Path(name)
    _require(relative.name == name and relative.drive == "", f"Expected a filename within {directory}: {name!r}.")
    source = directory / relative
    _require(
        source.is_file() and not source.is_symlink() and source.stat().st_size > 0,
        f"Missing, empty or linked evidence: {source}",
    )
    shutil.copyfile(source, destination)
    observed = _sha256(destination)
    _require(observed == digest, f"Evidence SHA-256 mismatch for {source}.")
    return observed


def _validate_metrics(flow: float, metrics: dict[str, float], origin: str) -> None:
    for key, value in metrics.items():
        _number(value, f"{origin} {key}")
    _require(metrics["headwater_elevation"] > INLET_INVERT_M, f"{origin} headwater is at/below inlet invert.")
    _require(metrics["barrel_discharge"] > 0, f"{origin} barrel discharge must be positive.")
    _require(metrics["outlet_velocity"] > 0, f"{origin} outlet velocity must be positive.")
    _require(metrics["roadway_discharge"] == 0, f"{origin} roadway discharge is unexpected in this case.")
    balance_error = abs(metrics["barrel_discharge"] + metrics["roadway_discharge"] - flow)
    _require(
        balance_error <= FLOW_BALANCE_TOLERANCE_M3_S + math.ulp(flow), f"{origin} flow partition does not balance."
    )


def _read_native_results(path: Path, plan: dict) -> tuple[list[dict], list[dict]]:
    rst = path.with_suffix(".rst")
    _require(rst.is_file() and rst.stat().st_size > 0, "HY-8 did not write a fresh nonempty RST summary.")
    summary = parse_rst_with_units(rst)
    rsql = path.with_suffix(".rsql")
    profiles = parse_rsql_with_units(rsql) if rsql.is_file() else None
    crossing = plan["inputs"]["crossing"]
    _require(set(summary.data) == {crossing}, f"Expected only {crossing!r} in the native RST crossing summary.")
    required_units = {
        ("crossing", None, "flow"),
        ("crossing", None, "headwater"),
        ("crossing", None, "roadway"),
        ("culvert", 0, "discharge"),
        ("culvert", 0, "outlet_velocity"),
    }
    declared_si = {
        (unit.table, unit.culvert_index, unit.field)
        for unit in summary.unit_evidence
        if unit.crossing == crossing and unit.basis == "declared" and unit.factor == 1.0
    }
    _require(required_units <= declared_si, "Native RST lacks required explicit SI report units.")
    results = Hy8Results(summary.data[crossing], profiles.data.get(crossing, []) if profiles else None)
    targets = plan["inputs"]["flows_m3_s"]
    observed = []
    for target, row in zip(targets, results.require_flows(targets), strict=True):
        _require(row.flow > 0 and not row.overtopping, "Native result must have positive flow and no overtopping.")
        _require(
            [(barrel.index, barrel.name) for barrel in row.culverts] == [(0, plan["inputs"]["culvert"])],
            "Native result must have one named culvert at index zero.",
        )
        barrel = row.culverts[0]
        metrics = {
            "headwater_elevation": row.headwater_elevation,
            "barrel_discharge": barrel.discharge,
            "outlet_velocity": barrel.outlet_velocity,
            "roadway_discharge": row.roadway_discharge,
        }
        _validate_metrics(row.flow, metrics, "Native")
        observed.append({"flow_m3_s": target, "reported_flow_m3_s": row.flow, "flow_type": barrel.flow_type, **metrics})
    unit_evidence = (*summary.unit_evidence, *(profiles.unit_evidence if profiles else ()))
    return observed, [asdict(unit) for unit in unit_evidence]


def _compare(observed: list[dict], reference: list[dict], tolerances: dict[str, float]) -> list[dict]:
    discrepancies = []
    for native, expected in zip(observed, reference, strict=True):
        for key, units in METRIC_UNITS.items():
            delta = native[key] - expected[key]
            tolerance = tolerances[key]
            roundoff = math.ulp(native[key]) + math.ulp(expected[key])
            discrepancies.append(
                {
                    "flow_m3_s": native["flow_m3_s"],
                    "metric": key,
                    "units": units,
                    "native": native[key],
                    "reference": expected[key],
                    "native_minus_reference": delta,
                    "absolute_tolerance": tolerance,
                    "status": "within_tolerance" if abs(delta) <= tolerance + roundoff else "outside_tolerance",
                }
            )
    return discrepancies


def _verify_project_identity(project: Path, plan: dict) -> None:
    lines = project.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    _require(bool(lines) and lines[0].strip() == "HY8PROJECTFILE80", "Expected a HY-8 v8 project header.")
    for card, field in (("STARTCROSSING", "crossing"), ("STARTCULVERT", "culvert")):
        values = [
            parts[1].strip('"')
            for line in lines
            if (parts := line.split(maxsplit=1)) and parts[0] == card and len(parts) == 2
        ]
        _require(values == [plan["inputs"][field]], f"GUI project {field} identity differs from the case plan.")


def _run_case(plan: dict, inputs: Path, output: Path, exe: Executor, report: dict) -> None:
    manifest_path = inputs / "case.json"
    retained_manifest = output / manifest_path.name
    shutil.copyfile(manifest_path, retained_manifest)
    manifest = _mapping(json.loads(retained_manifest.read_text(encoding="utf-8")), "case manifest")
    gui = _mapping(manifest.get("gui"), "GUI provenance")
    reference = _mapping(manifest.get("reference"), "reference provenance")
    _require(gui.get("version") == HY8_VERSION, f"Expected GUI evidence for HY-8 {HY8_VERSION}.")
    for key in ("author", "review"):
        _content(gui, key)
    for key in ("author", "method", "version", "comparison_basis", "tolerance_basis"):
        _content(reference, key)
    _validate_inputs(gui, reference, plan)
    tolerances, rows = _validated_reference(reference, plan["inputs"]["flows_m3_s"])

    retained_project = output / "gui-original.hy8"
    project_hash = _artifact(inputs, "gui.hy8", _content(gui, "project_sha256"), retained_project)
    _verify_project_identity(retained_project, plan)
    evidence_hashes = {project_hash}
    for label, source in (("gui", gui), ("reference", reference)):
        name = _content(source, "evidence")
        digest = _content(source, "evidence_sha256")
        _require(digest not in evidence_hashes, "GUI project, GUI review and reference evidence must be distinct.")
        evidence_hashes.add(_artifact(inputs, name, digest, output / f"{label}-evidence{Path(name).suffix}"))

    # Give the analysis a fresh basename with no original result sidecars.
    project = output / "native.hy8"
    shutil.copyfile(retained_project, project)
    report["command"] = [str(exe.exe_path), "-OpenRunSave", str(project)]
    process = exe.open_run_save(project, check=False)
    report["process"] = {"returncode": process.returncode, "stdout": process.stdout, "stderr": process.stderr}
    _require(process.returncode == 0, f"HY-8 exited with code {process.returncode}.")
    _verify_project_identity(project, plan)
    observed, unit_evidence = _read_native_results(project, plan)
    report["native_rows"] = observed
    report["native_units"] = unit_evidence
    discrepancies = _compare(observed, rows, tolerances)
    report["discrepancies"] = discrepancies
    report["status"] = (
        "discrepancy" if any(row["status"] == "outside_tolerance" for row in discrepancies) else "matched"
    )


def _windows_file_version(path: Path) -> str:
    powershell = shutil.which("powershell.exe")
    if powershell is None:
        msg = "Windows PowerShell is required to verify the HY-8 executable version."
        raise FileNotFoundError(msg)
    command = (
        "$ErrorActionPreference = 'Stop'; "
        "$v = [System.Diagnostics.FileVersionInfo]::GetVersionInfo($env:RUN_HY8_ARCH_COMPARISON_EXE); "
        "'{0}.{1}.{2}.{3}' -f $v.FileMajorPart,$v.FileMinorPart,$v.FileBuildPart,$v.FilePrivatePart"
    )
    result = subprocess.run(  # noqa: S603 - Fixed PowerShell command. The executable path is data.
        [powershell, "-NoProfile", "-NonInteractive", "-Command", command],
        env={**os.environ, "RUN_HY8_ARCH_COMPARISON_EXE": str(path.resolve())},
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    return result.stdout.strip()


def run(plans: dict[str, dict], evidence: Path, output: Path, exe: Executor, *, exe_version: str) -> int:
    _require(exe_version == HY8_VERSION, f"Expected HY-8 FileVersion {HY8_VERSION}, found {exe_version!r}.")
    output = output.resolve()
    shape_db = exe.exe_path.with_name("ShapeDB.dat")
    _require(_sha256(shape_db) == ARCH_BOX_CATALOGUE_SOURCE_SHA256, f"Expected pinned ShapeDB at {shape_db}.")
    output.mkdir(parents=True)
    provenance = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "script_sha256": _sha256(Path(__file__)),
        "results_parser_sha256": _sha256(ROOT / "src" / "run_hy8" / "results.py"),
        "executor_source_sha256": _sha256(ROOT / "src" / "run_hy8" / "executor.py"),
        "hy8_exe": str(exe.exe_path),
        "hy8_exe_file_version": exe_version,
        "hy8_exe_sha256": _sha256(exe.exe_path),
        "shape_db": str(shape_db),
        "shape_db_sha256": ARCH_BOX_CATALOGUE_SOURCE_SHA256,
    }
    batches = {}
    for case_id, plan in plans.items():
        case_output = output / case_id
        case_output.mkdir()
        report = {
            "plan": {key: value for key, value in plan.items() if key != "manifest_template"},
            "status": "invalid_or_missing_evidence",
        }
        try:
            _run_case(plan, evidence / case_id, case_output, exe, report)
        except (OSError, ValueError, OverflowError, subprocess.SubprocessError) as exc:
            report["error"] = f"{type(exc).__name__}: {exc}"
            if "command" in report:
                report["status"] = "native_run_failed"
        report["artifacts_sha256"] = {
            path.name: _sha256(path) for path in sorted(case_output.iterdir()) if path.is_file()
        }
        batches[case_id] = report
        print(f"{case_id}: {report['status']}")
    (output / "comparison.json").write_text(_json_text({"provenance": provenance, "cases": batches}), encoding="utf-8")
    return int(any(report["status"] != "matched" for report in batches.values()))


def write_templates(plans: dict[str, dict], destination: Path) -> None:
    """Create a fresh evidence tree. Never replace an existing review or project."""
    destination.mkdir(parents=True, exist_ok=False)
    (destination / "arch-plan.json").write_text(_json_text(plans), encoding="utf-8")
    for case_id, plan in plans.items():
        folder = destination / case_id
        folder.mkdir()
        (folder / "case.json").write_text(_json_text(plan["manifest_template"]), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    command = parser.add_subparsers(dest="mode", required=True)
    dry_run = command.add_parser("prepare", help="Print the pinned case plan and evidence templates as JSON.")
    dry_run.add_argument("--templates", type=Path, help="Create a new evidence directory with blank manifests.")
    execute = command.add_parser("run", help="Compare fresh Windows HY-8 results with reviewed reference evidence.")
    for subparser in (dry_run, execute):
        subparser.add_argument("--case", action="append", choices=[case.case_id for case in CASES])
    execute.add_argument("--evidence", type=Path, required=True)
    execute.add_argument(
        "--output", type=Path, required=True, help="A new directory for all output and copied evidence."
    )
    execute.add_argument("--exe", type=Path, help="Path to HY-8 8.0.1.2.")
    args = parser.parse_args()
    plans = prepare(tuple(case for case in CASES if not args.case or case.case_id in args.case))
    if args.mode == "prepare":
        if args.templates:
            write_templates(plans, args.templates)
        print(_json_text(plans), end="")
        return 0
    try:
        executable = Hy8Executable(args.exe)
        version = _windows_file_version(executable.exe_path)
        return run(plans, args.evidence, args.output, executable, exe_version=version)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"Native comparison setup failed: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
