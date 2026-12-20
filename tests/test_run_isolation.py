"""Regression checks for reused workspaces and unattended execution."""

from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from run_hy8 import Hy8Executable, cli
from run_hy8.config import load_project_from_json

from .sample_data import CONFIG_JSON


def test_old_reports_are_never_reused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = tmp_path / "source.json"
    config.write_text(CONFIG_JSON, encoding="utf-8")
    crossing = load_project_from_json(config).crossings[0]
    old = tmp_path / "Sample Crossing_hw_from_q_run_001.rst"
    old.write_text(
        "Dialog: Summary of Flows at Crossing - Sample Crossing\nTotal Discharge (cms),10\n"
        "Headwater Elevation (m),12.34\nRoadway Discharge (cms),0\n",
        encoding="utf-8",
    )
    stub = Mock(spec=Hy8Executable)
    stub.open_run_save.return_value = subprocess.CompletedProcess([], 0, stdout="", stderr="")
    for _ in range(2):
        with pytest.raises(FileNotFoundError):
            crossing.hw_from_q(10, hy8=stub, workspace=tmp_path)
    paths = [call.kwargs["hy8_file"] for call in stub.open_run_save.call_args_list]
    assert paths[0].parent != paths[1].parent
    assert all(path.parent.parent == tmp_path for path in paths)
    monkeypatch.setattr(cli, "Hy8Executable", lambda **_kwargs: stub)
    out = old.with_suffix(".hy8")
    out.write_text("previous", encoding="utf-8")
    with pytest.raises(SystemExit, match="rst"):
        cli.main(["build", "--config", str(config), "--output", str(out), "--run-exe", "test.exe", "--overwrite"])
    assert out.read_text(encoding="utf-8") == "previous"
    assert old.is_file()


@pytest.mark.parametrize("timeout", [0, -1, float("inf"), float("nan")])
def test_invalid_timeout(timeout: float) -> None:
    with pytest.raises(ValueError, match="timeout"):
        Hy8Executable(Path("unused.exe"), timeout=timeout)


def test_process_timeout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "input.hy8"
    path.touch()
    monkeypatch.setattr(Hy8Executable, "_ensure_windows", staticmethod(lambda: None))
    monkeypatch.setattr(subprocess, "STARTUPINFO", lambda: SimpleNamespace(dwFlags=0), raising=False)
    monkeypatch.setattr(subprocess, "STARTF_USESHOWWINDOW", 1, raising=False)
    monkeypatch.setattr(subprocess, "SW_HIDE", 0, raising=False)
    run = Mock(side_effect=subprocess.TimeoutExpired("HY8", 7))
    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(subprocess.TimeoutExpired):
        Hy8Executable(path, timeout=7).open_run_save(path)
    assert run.call_args.kwargs["timeout"] == 7
