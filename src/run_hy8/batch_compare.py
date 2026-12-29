"""Batch HY-8 runner that compares spreadsheet values against HY-8 outputs."""

from __future__ import annotations

import argparse
import concurrent.futures
import math
import os
import re
import tempfile
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import cast

import pandas as pd

from . import (
    CircularConcreteInlet,
    CulvertBarrel,
    CulvertCrossing,
    CulvertMaterial,
    CulvertShape,
    FlowDefinition,
    FlowMethod,
    Hy8Executable,
    Hy8FileWriter,
    Hy8Project,
    RoadwayOvertoppingError,
    RoadwaySurface,
    UnitSystem,
    check_roadway_overtopping,
    validate_flow_range_precision,
)
from .results import Hy8Results, parse_rsql, parse_rst

_AnalystCsvWriter = Callable[[Path, Iterable[str], Iterable[Mapping[str, object]]], None]


@dataclass(slots=True)
class Scenario:
    """One SI circular concrete crossing from the source workbook."""

    index: int
    internal_name: str
    chan_id: str
    q: float
    v_reported: float
    us_headwater_reported: float
    ds_headwater: float
    length: float
    mannings_n: float
    us_invert: float
    ds_invert: float
    height_m: float
    barrels: int
    roadway_crest: float

    @property
    def crossing_name(self) -> str:
        """Build a report key using the source row to disambiguate channel IDs."""
        safe_chan = re.sub(r"[^A-Za-z0-9]+", "_", self.chan_id or "CHAN")
        return f"S{self.index:05d}_{safe_chan}"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse batch options, retaining the original 20-scenario preview limit."""
    parser = argparse.ArgumentParser(description="Generate HY-8 velocities/headwaters for spreadsheet scenarios.")
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("results-to-check.xlsx"),
        help="Excel source file.",
    )
    parser.add_argument(
        "--exe",
        type=Path,
        default=Path(r"C:\Program Files\HY-8 8.00\HY864.exe"),
        help="HY-8 executable path.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("hy8_velocity_comparison.csv"),
        help="CSV comparison output.",
    )
    parser.add_argument(
        "--spreadsheet-output",
        type=Path,
        help="Optional analyst CSV with formula-like text escaped. Requires run-hy8[analyst].",
    )
    parser.add_argument(
        "--workdir",
        type=Path,
        default=Path("hy8_batches"),
        help="Parent for retained, isolated run directories.",
    )
    parser.add_argument("--batch-size", type=int, default=75, help="Number of crossings per HY-8 batch.")
    parser.add_argument(
        "--max-batches",
        type=int,
        default=0,
        help="Optional limit on processed batches (0 = all).",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=max(1, (os.cpu_count() or 4) // 2),
        help="Parallel HY-8 processes.",
    )
    parser.add_argument(
        "--max-scenarios",
        type=int,
        default=20,
        help="Maximum number of scenarios to process (0 = all).",
    )
    return parser.parse_args(argv)


def load_scenarios(path: Path, *, skip_zero_flow: bool = True) -> tuple[list[Scenario], int]:
    """Read an SI workbook and preserve source indices, including gaps from skipped zero flows."""
    df = pd.read_excel(path)  # pyright: ignore[reportUnknownMemberType] - optional workbook engine stubs
    required: list[str] = [
        "internalName",
        "Chan ID",
        "Q",
        "V",
        "US_h",
        "DS_h",
        "Length",
        "n or Cd",
        "US Invert",
        "DS Invert",
        "Height",
        "number_interp",
    ]
    missing: list[str] = [col for col in required if col not in df.columns]
    if missing:
        msg = f"Missing columns: {missing}"
        raise ValueError(msg)

    zero_flow_skipped = 0
    scenarios: list[Scenario] = []
    for idx, row in enumerate(df.to_dict(orient="records")):
        try:
            q = float(row["Q"])
            if skip_zero_flow and q == 0:
                zero_flow_skipped += 1
                continue
            height = float(row["Height"])
            upstream = float(row["US Invert"])
            count = float(row["number_interp"])
            scenario = Scenario(
                index=idx,
                internal_name=str(row["internalName"]).strip(),
                chan_id=str(row["Chan ID"]).strip(),
                q=q,
                v_reported=float(row["V"]),
                us_headwater_reported=float(row["US_h"]),
                ds_headwater=float(row["DS_h"]),
                length=float(row["Length"]),
                mannings_n=float(row["n or Cd"]),
                us_invert=upstream,
                ds_invert=float(row["DS Invert"]),
                height_m=height,
                barrels=_barrel_count(count),
                roadway_crest=upstream + 10 * height,
            )
            _validate_inputs(scenario)
        except (ValueError, TypeError, OverflowError) as exc:
            msg = f"Invalid Excel row {idx + 2}: {exc}"
            raise ValueError(msg) from exc
        scenarios.append(scenario)
    return scenarios, zero_flow_skipped


def _barrel_count(count: float) -> int:
    if not count.is_integer() or count < 1:
        msg = "number_interp must be a positive integer"
        raise ValueError(msg)
    return int(count)


def _validate_inputs(scenario: Scenario) -> None:
    for field, value in (
        ("Q", scenario.q),
        ("Height", scenario.height_m),
        ("Length", scenario.length),
        ("n or Cd", scenario.mannings_n),
    ):
        if not math.isfinite(value) or value <= 0:
            msg = f"{field} must be finite and positive"
            raise ValueError(msg)
    if not all(
        math.isfinite(x)
        for x in (scenario.us_invert, scenario.ds_invert, scenario.ds_headwater, scenario.roadway_crest)
    ):
        msg = "Invert, tailwater and crest elevations must be finite"
        raise ValueError(msg)
    if scenario.ds_headwater < scenario.ds_invert:
        msg = "DS_h cannot be below DS Invert"
        raise ValueError(msg)


def build_crossing(scenario: Scenario) -> CulvertCrossing:
    """Keep the comparison roadway high and flat, using the two constant-roadway endpoints."""
    _validate_inputs(scenario)
    crossing = CulvertCrossing(name=scenario.crossing_name)
    flow = FlowDefinition(method=FlowMethod.MIN_DESIGN_MAX)
    flow.minimum, flow.design, flow.maximum = build_flow_range(scenario.q)
    flow.user_values = [flow.minimum, flow.design, flow.maximum]
    crossing.flow = flow
    crossing.tailwater.set_constant(elevation=scenario.ds_headwater, invert=scenario.ds_invert)
    diameter_m = scenario.height_m
    roadway_width = max(5.0, diameter_m * 6)
    crest = scenario.roadway_crest
    crossing.roadway.width = roadway_width
    crossing.roadway.stations = [-roadway_width / 2, roadway_width / 2]
    crossing.roadway.elevations = [crest, crest]
    crossing.roadway.surface = RoadwaySurface.PAVED

    barrel = CulvertBarrel(name="Barrel 1")
    barrel.shape = CulvertShape.CIRCLE
    barrel.material = CulvertMaterial.CONCRETE
    barrel.inlet_configuration = CircularConcreteInlet.SQUARE_EDGE_WITH_HEADWALL
    barrel.span = diameter_m
    barrel.rise = diameter_m
    barrel.number_of_barrels = scenario.barrels
    barrel.inlet_invert_elevation = scenario.us_invert
    barrel.outlet_invert_elevation = scenario.ds_invert
    barrel.inlet_invert_station = 0.0
    barrel.outlet_invert_station = scenario.length
    barrel.manning_n_top = scenario.mannings_n
    barrel.manning_n_bottom = scenario.mannings_n
    crossing.culverts.append(barrel)
    return crossing


def build_flow_range(q: float) -> tuple[float, float, float]:
    """Bracket the requested design flow without substituting a different discharge."""
    bounds = 0.9 * q, q, 1.1 * q
    validate_flow_range_precision(*bounds, units=UnitSystem.SI)
    return bounds


def build_record(
    scenario: Scenario,
    *,
    status: str,
    message: str,
    workdir: str,
    flow_used: float = math.nan,
    velocity_calc: float = math.nan,
    headwater_calc: float = math.nan,
    roadway_max: float = math.nan,
    overtopping: bool | str = "",
    flow_type: str = "",
) -> dict[str, float | str]:
    """Keep the original comparison CSV schema for successful and failed scenarios."""
    return {
        "index": scenario.index,
        "internalName": scenario.internal_name,
        "Chan ID": scenario.chan_id,
        "Q_input": scenario.q,
        "Q_used": flow_used,
        "V_reported": scenario.v_reported,
        "V_calc": velocity_calc,
        "V_diff": (
            velocity_calc - scenario.v_reported
            if not math.isnan(scenario.v_reported) and not math.isnan(velocity_calc)
            else math.nan
        ),
        "US_h_reported": scenario.us_headwater_reported,
        "US_h_calc": headwater_calc,
        "US_h_diff": (
            headwater_calc - scenario.us_headwater_reported
            if not math.isnan(scenario.us_headwater_reported) and not math.isnan(headwater_calc)
            else math.nan
        ),
        "DS_h": scenario.ds_headwater,
        "Length": scenario.length,
        "n_or_Cd": scenario.mannings_n,
        "US Invert": scenario.us_invert,
        "DS Invert": scenario.ds_invert,
        "Height_m": scenario.height_m,
        "Barrels": scenario.barrels,
        "RoadwayCrest": scenario.roadway_crest,
        "RoadwayDischargeMax": roadway_max,
        "Overtopping": overtopping,
        "FlowType": flow_type,
        "status": status,
        "message": message,
        "workdir": workdir,
    }


def process_batch(
    scenarios: list[Scenario],
    batch_index: int,
    exe_path: Path,
    workdir: Path,
) -> list[dict[str, float | str]]:
    """Run an isolated project, never interpreting failed solver output as evidence."""
    batch_dir = workdir / f"batch_{batch_index:04d}"
    batch_dir.mkdir(parents=True, exist_ok=False)
    project = Hy8Project(title=f"batch_{batch_index}", designer="batch-tool", units=UnitSystem.SI)
    pending: list[Scenario] = []
    records: list[dict[str, float | str] | None] = []
    for scenario in scenarios:
        try:
            crossing = build_crossing(scenario)
        except ValueError as exc:
            records.append(build_record(scenario, status="error", message=str(exc), workdir=str(batch_dir)))
        else:
            project.crossings.append(crossing)
            pending.append(scenario)
            records.append(None)
    try:
        solved = _solve_project(project, pending, exe_path, batch_dir) if pending else []
    except (OSError, RuntimeError, ValueError) as exc:
        solved = [
            build_record(scenario, status="error", message=f"{type(exc).__name__}: {exc}", workdir=str(batch_dir))
            for scenario in pending
        ]
    solved_records = iter(solved)
    return [record if record is not None else next(solved_records) for record in records]


def _solve_project(
    project: Hy8Project,
    scenarios: list[Scenario],
    exe_path: Path,
    batch_dir: Path,
) -> list[dict[str, float | str]]:
    hy8_path = batch_dir / "batch.hy8"
    Hy8FileWriter(project).write(hy8_path)
    executor = Hy8Executable(exe_path)
    result = executor.open_run_save(hy8_path, check=False)
    if result.returncode:
        detail = (result.stderr or result.stdout or "").strip()[-1000:]
        msg = f"HY-8 returned {result.returncode}. {detail}"
        raise RuntimeError(msg)
    parsed = parse_rst(hy8_path.with_suffix(".rst"))
    profiles = parse_rsql(hy8_path.with_suffix(".rsql"))
    records: list[dict[str, float | str]] = []
    for scenario in scenarios:
        name = scenario.crossing_name
        try:
            results = Hy8Results(parsed[name], profiles.get(name))
            row = results.require_flow(scenario.q)
            check_roadway_overtopping(results, name)
        except (ValueError, KeyError, RoadwayOvertoppingError) as exc:
            message = f"Missing crossing {name}" if isinstance(exc, KeyError) else str(exc)
            records.append(build_record(scenario, status="error", message=message, workdir=str(batch_dir)))
            continue
        if not math.isfinite(row.velocity):
            records.append(
                build_record(
                    scenario, status="error", message="Missing or non-finite outlet velocity", workdir=str(batch_dir)
                )
            )
            continue
        at_crest = row.headwater_elevation >= scenario.roadway_crest - 1e-3
        records.append(
            build_record(
                scenario,
                status="error" if at_crest else "ok",
                message="Headwater reaches artificial roadway crest" if at_crest else "",
                workdir=str(batch_dir),
                flow_used=row.flow,
                velocity_calc=row.velocity,
                headwater_calc=row.headwater_elevation,
                roadway_max=results.roadway_max(),
                overtopping=row.overtopping,
                flow_type=row.flow_type,
            )
        )
    return records


def run_batches(
    scenarios: list[Scenario],
    *,
    exe_path: Path,
    workdir: Path,
    batch_size: int,
    workers: int,
) -> list[dict[str, float | str]]:
    """Return a row per requested scenario in input order, including worker failures."""
    if batch_size <= 0 or workers <= 0 or not scenarios:
        msg = "Choose positive batch size and workers and supply at least one scenario."
        raise ValueError(msg)
    workdir.mkdir(parents=True, exist_ok=True)
    run_dir = Path(tempfile.mkdtemp(prefix="run-", dir=workdir))
    records: list[dict[str, float | str]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        jobs: list[tuple[concurrent.futures.Future[list[dict[str, float | str]]], list[Scenario], int]] = []
        for index, start in enumerate(range(0, len(scenarios), batch_size), 1):
            batch = scenarios[start : start + batch_size]
            jobs.append((pool.submit(process_batch, batch, index, exe_path, run_dir), batch, index))
        for job, batch, index in jobs:
            try:
                rows = job.result()
                if [row["index"] for row in rows] != [scenario.index for scenario in batch]:
                    msg = "Incomplete or misordered batch"
                    raise ValueError(msg)  # noqa: TRY301 - treat an incomplete result as a failed worker
            except Exception as exc:  # noqa: BLE001 - report every failed worker in the CSV
                rows = [
                    build_record(
                        scenario,
                        status="error",
                        message=f"{type(exc).__name__}: {exc}",
                        workdir=str(run_dir / f"batch_{index:04d}"),
                    )
                    for scenario in batch
                ]
            records.extend(rows)
    return records


def _write_machine_csv(output: Path, rows: list[dict[str, float | str]]) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as handle:
        temp = Path(handle.name)
    try:
        pd.DataFrame(rows).to_csv(temp, index=False)
        temp.replace(output)
    finally:
        temp.unlink(missing_ok=True)


def _load_analyst_csv_writer() -> _AnalystCsvWriter:
    try:
        module = import_module("ryan_core.functions.csv_safety")
        return cast(_AnalystCsvWriter, module.write_safe_csv)
    except (ImportError, AttributeError) as exc:
        msg = 'Install "run-hy8[analyst]" to use --spreadsheet-output.'
        raise SystemExit(msg) from exc


def _write_analyst_csv(output: Path, rows: list[dict[str, float | str]], writer: _AnalystCsvWriter) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    # Like the machine CSV, write missing numeric values as empty cells.
    analyst_rows = (
        {field: None if isinstance(value, float) and math.isnan(value) else value for field, value in row.items()}
        for row in rows
    )
    with tempfile.TemporaryDirectory(dir=output.parent) as staging_dir:
        temp = Path(staging_dir) / output.name
        writer(temp, rows[0], analyst_rows)
        temp.replace(output)


def main(argv: list[str] | None = None) -> int:
    """Write a complete comparison and return nonzero on any failed scenario."""
    args = parse_args(argv)
    if args.max_batches < 0 or args.max_scenarios < 0 or args.batch_size <= 0 or args.workers <= 0:
        msg = "Limits must be non-negative and batch size and workers must be positive."
        raise SystemExit(msg)
    output = Path(args.output)
    spreadsheet_output: Path | None = args.spreadsheet_output
    protected = {args.input.resolve(), args.exe.resolve()}
    if output.resolve() in protected:
        msg = "CSV output must differ from input workbook and executable."
        raise SystemExit(msg)
    if spreadsheet_output is not None and spreadsheet_output.resolve() in protected | {output.resolve()}:
        msg = "Spreadsheet output must differ from the machine CSV, input workbook and executable."
        raise SystemExit(msg)
    analyst_writer = _load_analyst_csv_writer() if spreadsheet_output is not None else None
    scenarios, skipped = load_scenarios(args.input)
    available = len(scenarios)
    if args.max_scenarios:
        scenarios = scenarios[: args.max_scenarios]
    if args.max_batches:
        scenarios = scenarios[: args.batch_size * args.max_batches]
    print(f"Selected {len(scenarios)} of {available} scenarios ({skipped} zero-flow rows skipped).")
    if not scenarios:
        msg = "No nonzero scenarios available for comparison."
        raise SystemExit(msg)
    rows = run_batches(
        scenarios,
        exe_path=args.exe,
        workdir=args.workdir,
        batch_size=args.batch_size,
        workers=args.workers,
    )
    _write_machine_csv(output, rows)
    if spreadsheet_output is not None and analyst_writer is not None:
        _write_analyst_csv(spreadsheet_output, rows, analyst_writer)
        print(f"Wrote analyst CSV to {spreadsheet_output}.")
    errors = sum(row["status"] != "ok" for row in rows)
    print(f"Wrote {len(rows)} rows to {output} ({errors} errors).")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
