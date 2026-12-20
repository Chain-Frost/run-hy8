"""Check user-facing HY-8 examples before any native solver run."""

from __future__ import annotations

import json
from pathlib import Path

from run_hy8 import Hy8FileWriter, UnitSystem, project_from_mapping
from scripts.demo_hydraulics_wrappers import build_manual_crossing, ensure_manual_matches, load_reference_crossing


def test_manual_example_reconstructs_reference_in_si(tmp_path: Path) -> None:
    reference_project, reference = load_reference_crossing()
    manual_project, manual = build_manual_crossing()
    assert manual_project.units is reference_project.units is UnitSystem.SI
    ensure_manual_matches(reference, manual)
    assert Hy8FileWriter(manual_project).write(tmp_path / "manual.hy8").is_file()


def test_readme_json_example_builds_english_project(tmp_path: Path) -> None:
    readme = (Path(__file__).parents[1] / "README.md").read_text(encoding="utf-8")
    example = readme.split("```json\n", 1)[1].split("```", 1)[0]
    project = project_from_mapping(json.loads(example))
    assert project.units is UnitSystem.ENGLISH
    assert Hy8FileWriter(project).write(tmp_path / "english.hy8").is_file()
