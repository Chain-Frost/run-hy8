"""CLI-level tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from run_hy8 import Hy8Project, cli
from run_hy8.config import load_project_from_json

from .sample_data import CONFIG_JSON


def test_validate_only_mode(tmp_path: Path) -> None:
    config_path: Path = tmp_path / "project.json"
    config_path.write_text(CONFIG_JSON, encoding="utf-8")
    output_path: Path = tmp_path / "result.hy8"

    exit_code: int = cli.main(
        [
            "build",
            "--config",
            str(config_path),
            "--output",
            str(output_path),
            "--validate-only",
        ]
    )
    assert exit_code == 0
    assert not output_path.exists()

    # Sanity-check that the configuration can still be built when needed.
    project: Hy8Project = load_project_from_json(path=config_path)
    assert isinstance(project, Hy8Project)


def test_validate_bundled_bom_sample(tmp_path: Path) -> None:
    sample = Path(__file__).resolve().parents[1] / "sample_project.json"
    output = tmp_path / "unused.hy8"
    assert cli.main(["build", "--config", str(sample), "--output", str(output), "--validate-only"]) == 0
    assert not output.exists()


@pytest.mark.parametrize("options", [["--validate-only"], []])
def test_build_and_validate_reject_non_catalogue_ellipse(tmp_path: Path, options: list[str]) -> None:
    config = tmp_path / "ellipse.json"
    config.write_text(
        CONFIG_JSON.replace('"circle"', '"elliptical"').replace(
            '"rise": 4.0', '"rise": 2.5, "outlet_invert_station": 25.0'
        ),
        encoding="utf-8-sig",
    )
    output = tmp_path / "output.hy8"
    with pytest.raises(SystemExit, match="Unsupported HY-8 Concrete elliptical size"):
        cli.main(["build", "--config", str(config), "--output", str(output), *options])
    assert not output.exists()
