"Simple CLI entry point for run-hy8."

from __future__ import annotations

import argparse
import tempfile
from _collections_abc import Sequence
from pathlib import Path
from subprocess import SubprocessError

from .config import load_project_from_json
from .executor import Hy8Executable
from .models import (
    CulvertBarrel,
    CulvertCrossing,
    FlowDefinition,
    Hy8Project,
    RoadwayProfile,
    TailwaterDefinition,
)
from .overtopping import RoadwayOvertoppingError, check_roadway_overtopping
from .results import FlowProfile, Hy8Results, Hy8Series, parse_rsql, parse_rst
from .type_helpers import FlowMethod, RoadwayOvertoppingPolicy, RoadwayShape
from .writer import Hy8FileWriter


def main(argv: Sequence[str] | None = None) -> int:
    """Parse command line arguments and dispatch the requested subcommand."""
    parser: argparse.ArgumentParser = argparse.ArgumentParser(
        description="Utilities for generating HY-8 project files."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    demo_parser: argparse.ArgumentParser = subparsers.add_parser(
        name="demo",
        help="Write a demo .hy8 file that demonstrates the domain model and serialization.",
    )
    demo_parser.add_argument("--output", type=Path, default=Path("demo.hy8"), help="Destination .hy8 file.")
    demo_parser.add_argument("--overwrite", action="store_true", help="Replace output if it already exists.")

    build_parser: argparse.ArgumentParser = subparsers.add_parser(
        name="build",
        help="Generate a HY-8 file from a JSON configuration, optionally running HY-8 afterward.",
    )
    build_parser.add_argument(
        "--config",
        type=Path,
        required=True,
        help="Path to the JSON configuration file.",
    )
    build_parser.add_argument("--output", type=Path, required=True, help="Destination HY-8 file.")
    build_parser.add_argument("--overwrite", action="store_true", help="Replace the output file if it exists.")
    build_parser.add_argument(
        "--roadway-overtopping",
        choices=[policy.value for policy in RoadwayOvertoppingPolicy],
        default="error",
        help="Policy for actual roadway discharge after execution (default: error).",
    )
    build_parser.add_argument(
        "--run-exe",
        type=Path,
        help="Optional HY-8 executable path. When provided, -OpenRunSave is executed after writing the project.",
    )
    build_parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate the configuration without writing a .hy8 file or invoking HY-8.",
    )

    args: argparse.Namespace = parser.parse_args(list(argv) if argv is not None else None)
    if args.command == "demo":
        _run_demo(output=args.output, overwrite=args.overwrite)
        return 0
    if args.command == "build":
        _run_build(
            config_path=args.config,
            output=args.output,
            overwrite=args.overwrite,
            exe_path=args.run_exe,
            validate_only=args.validate_only,
            roadway_overtopping=RoadwayOvertoppingPolicy(args.roadway_overtopping),
        )
        return 0
    parser.error(message=f"Unhandled command {args.command}")
    return 1


def _run_demo(output: Path, *, overwrite: bool) -> None:
    """Write a small demo HY-8 project file so new users can inspect the format."""
    project: Hy8Project = Hy8Project(title="run-hy8 demo project", designer="Codex scaffolding")
    crossing: CulvertCrossing = CulvertCrossing(name="Demo Crossing")
    crossing.notes = "Automatically generated demo crossing."
    crossing.flow = FlowDefinition(
        method=FlowMethod.MIN_DESIGN_MAX,
        minimum=5.0,
        design=10.0,
        maximum=15.0,
        user_values=[5.0, 10.0, 15.0],
    )
    crossing.tailwater = TailwaterDefinition(invert_elevation=99.0, constant_elevation=100.5)
    crossing.roadway = RoadwayProfile(
        width=40.0,
        shape=RoadwayShape.IRREGULAR,
        stations=[-20.0, 0.0, 20.0],
        elevations=[102.0, 101.5, 102.0],
    )
    crossing.culverts.append(
        CulvertBarrel(
            name="Demo Culvert",
            span=4.0,
            rise=4.0,
            inlet_invert_elevation=99.0,
            outlet_invert_elevation=98.5,
        )
    )
    project.crossings.append(crossing)
    writer: Hy8FileWriter = Hy8FileWriter(project)
    path: Path = writer.write(output, overwrite=overwrite)
    print(f"Wrote demo HY-8 file to {path}")


def _run_build(
    config_path: Path,
    output: Path,
    *,
    overwrite: bool,
    exe_path: Path | None,
    validate_only: bool,
    roadway_overtopping: RoadwayOvertoppingPolicy = RoadwayOvertoppingPolicy.ERROR,
) -> None:
    """Build a HY-8 file from JSON configuration and optionally run HY-8 afterwards."""
    try:
        project: Hy8Project = _load_project(config_path)
        writer = Hy8FileWriter(project)
        if validate_only:
            writer.validate()
            print(f"{config_path} is valid.")
            return
        if exe_path is None:
            hy8_path = writer.write(output_path=output, overwrite=overwrite)
        else:
            hy8_path = output.with_suffix(".hy8")
            _run_checked(project, hy8_path, Hy8Executable(exe_path=exe_path), roadway_overtopping, overwrite=overwrite)
    except (TypeError, ValueError) as exc:
        msg = f"Invalid configuration: {exc}"
        raise SystemExit(msg) from exc
    except (OSError, SubprocessError, RoadwayOvertoppingError) as exc:
        raise SystemExit(str(exc)) from exc
    print(f"Wrote HY-8 file to {hy8_path}")


def _publish_run(staged: Path, output: Path, *, overwrite: bool) -> None:
    """Archive prior files only once the new results pass validation."""
    files = [output.with_suffix(ext) for ext in (".hy8", ".rst", ".rsql")]
    existing = [path for path in files if path.exists()]
    if existing:
        if not overwrite or not all(path.is_file() for path in existing):
            msg = "Existing HY-8 outputs require a new path or --overwrite for regular files."
            raise ValueError(msg)
        backup = Path(tempfile.mkdtemp(dir=output.parent, prefix="previous-hy8-"))
        print(f"Moving previous outputs to {backup}")
        for path in existing:
            path.rename(backup / path.name)
    for path in files:
        source = staged.with_suffix(path.suffix)
        if source.is_file():
            source.rename(path)


def _run_checked(
    project: Hy8Project, path: Path, executor: Hy8Executable, policy: RoadwayOvertoppingPolicy, *, overwrite: bool
) -> None:
    """Check isolated output before publishing the saved project and reports."""
    if not overwrite and any(path.with_suffix(ext).exists() for ext in (".hy8", ".rst", ".rsql")):
        msg = "HY-8 outputs already exist. Choose a new path or pass --overwrite."
        raise FileExistsError(msg)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent, prefix="hy8-") as directory:
        staged = Hy8FileWriter(project).write(Path(directory) / path.name, overwrite=False)
        result = executor.open_run_save(hy8_file=staged)
        for stream in (result.stdout, result.stderr):
            if stream and stream.strip():
                print(stream.strip())
        summaries: dict[str, Hy8Series] = parse_rst(staged.with_suffix(".rst"))
        profiles: dict[str, list[FlowProfile]] = parse_rsql(staged.with_suffix(".rsql"))
        for crossing in project.crossings:
            if crossing.name not in summaries:
                msg = f"HY-8 results did not contain crossing '{crossing.name}'."
                raise ValueError(msg)
            results = Hy8Results(entry=summaries[crossing.name], profiles=profiles.get(crossing.name))
            check_roadway_overtopping(results, crossing.name, policy)
        _publish_run(staged, path, overwrite=overwrite)


def _load_project(config_path: Path) -> Hy8Project:
    """Load an Hy8Project from supported configuration formats."""
    suffix: str = config_path.suffix.lower()
    if suffix == ".json":
        return load_project_from_json(config_path)
    msg: str = f"Unsupported configuration extension '{config_path.suffix}'. Use .json."
    raise ValueError(msg)
