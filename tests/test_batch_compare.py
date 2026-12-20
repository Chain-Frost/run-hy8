"""Exercise project generation and batch reporting without launching HY-8."""

from __future__ import annotations

import csv
from pathlib import Path
from subprocess import CompletedProcess

import pandas as pd
import pytest

from run_hy8 import batch_compare as batch
from scripts.sample_crossing_compare import prepare_output_dir


def _source(q: float = 2.0) -> dict[str, float | str]:
    return {
        "internalName": "A",
        "Chan ID": "Pipe",
        "Q": q,
        "V": 1.2,
        "US_h": 11,
        "DS_h": 9,
        "Length": 20,
        "n or Cd": 0.013,
        "US Invert": 9,
        "DS Invert": 8,
        "Height": 1.2,
        "number_interp": 1,
    }


def test_high_constant_roadway_and_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pd, "read_excel", lambda _: pd.DataFrame([_source(0), _source()]))
    scenarios, skipped = batch.load_scenarios(tmp_path / "source.xlsx")
    assert skipped == 1
    assert scenarios[0].index == 1
    crossing = batch.build_crossing(scenarios[0])
    assert crossing.validate() == []
    assert crossing.roadway.stations == pytest.approx([-3.6, 3.6])
    assert crossing.roadway.elevations == [21, 21]
    sentinel = tmp_path / "existing.txt"
    sentinel.write_text("keep", encoding="utf-8")
    assert prepare_output_dir(tmp_path, overwrite=True).parent == tmp_path
    assert sentinel.read_text(encoding="utf-8") == "keep"


@pytest.mark.parametrize(
    ("key", "value"), [("Height", 0), ("Length", -1), ("DS_h", 7), ("number_interp", 1.5), ("Q", float("nan"))]
)
def test_invalid_inputs_are_not_replaced(monkeypatch: pytest.MonkeyPatch, key: str, value: float) -> None:
    monkeypatch.setattr(pd, "read_excel", lambda _: pd.DataFrame([_source() | {key: value}]))
    with pytest.raises(ValueError, match="Invalid Excel row 2"):
        batch.load_scenarios(Path("source.xlsx"))


class _Solver:
    def __init__(self, _exe: Path) -> None:
        pass

    def open_run_save(self, path: Path, *, check: bool) -> CompletedProcess[str]:
        assert not check
        index = int(path.parent.name.split("_")[1]) - 1
        if index == 2:
            msg = "worker stopped"
            raise OSError(msg)
        path.with_suffix(".rst").write_text(
            f"Dialog: Summary of Flows at Crossing - S{index:05d}_Pipe\n"
            f"Total Discharge (cms),{1 if index == 3 else 2}\n"
            "Headwater Elevation (m),11.3\n"
            f"Roadway Discharge (cms),{1 if index == 4 else 0}\n"
            "Culvert: 0\n"
            "Dialog: Culvert Summary Table - Barrel 1\n"
            f"Outlet Velocity (m/s),{'--' if index == 5 else '1.4'}\n",
            encoding="utf-8",
        )
        return CompletedProcess(["fake"], 7 if index == 1 else 0, stdout="", stderr="solver failed")


def test_batch_cli_reports_all_failures(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pd, "read_excel", lambda _: pd.DataFrame([_source()] * 6))
    monkeypatch.setattr(batch, "Hy8Executable", _Solver)
    output = tmp_path / "report.csv"
    args = ["--output", str(output), "--workdir", str(tmp_path), "--batch-size", "1", "--workers", "2"]
    sentinel = tmp_path / "unrelated.txt"
    sentinel.write_text("keep", encoding="utf-8")
    for _ in range(2):
        assert batch.main(args) == 1
        with output.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        assert [row["index"] for row in rows] == list("012345")
        assert [row["status"] for row in rows] == ["ok"] + ["error"] * 5
        assert float(rows[0]["V_diff"]) == pytest.approx(0.2)
        assert "returned 7" in rows[1]["message"]
        assert "worker stopped" in rows[2]["message"]
        assert "roadway" in rows[4]["message"]
        assert "velocity" in rows[5]["message"]
    assert sentinel.read_text(encoding="utf-8") == "keep"
    assert len(list(tmp_path.glob("run-*"))) == 2
