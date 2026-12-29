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


def test_collapsed_batch_range_preserves_other_rows(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pd, "read_excel", lambda _: pd.DataFrame([_source(), _source(1e-12)]))
    monkeypatch.setattr(batch, "Hy8Executable", _Solver)
    scenarios, _ = batch.load_scenarios(tmp_path / "source.xlsx")
    rows = batch.process_batch(scenarios, 1, tmp_path / "unused.exe", tmp_path)
    assert [row["status"] for row in rows] == ["ok", "error"]
    assert "six-decimal cfs" in str(rows[1]["message"])
    assert rows[1]["Q_input"] == 1e-12
    assert "S00001_Pipe" not in (tmp_path / "batch_0001" / "batch.hy8").read_text(encoding="utf-8")

    rows = batch.process_batch(scenarios[1:], 2, tmp_path / "unused.exe", tmp_path)
    assert "six-decimal cfs" in str(rows[0]["message"])
    assert not (tmp_path / "batch_0002" / "batch.hy8").exists()


def test_optional_analyst_output_preserves_machine_values(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("ryan_core.functions.csv_safety")
    source = _source() | {"internalName": '=SUM(1, "2")', "Chan ID": "\t@channel", "V": 2.0}
    monkeypatch.setattr(pd, "read_excel", lambda _: pd.DataFrame([source]))
    monkeypatch.setattr(batch, "Hy8Executable", _Solver)
    # The fake report keys its crossing by the generated name.
    monkeypatch.setattr(batch.Scenario, "crossing_name", property(lambda _: "S00000_Pipe"))
    output = tmp_path / "machine.csv"
    analyst = tmp_path / "analyst.csv"
    args = ["--output", str(output), "--spreadsheet-output", str(analyst), "--workdir", str(tmp_path)]

    assert batch.main(args) == 0
    with output.open(encoding="utf-8", newline="") as handle:
        machine_row = next(csv.DictReader(handle))
    with analyst.open(encoding="utf-8-sig", newline="") as handle:
        analyst_row = next(csv.DictReader(handle))

    assert list(machine_row) == list(analyst_row)
    assert machine_row["internalName"] == '=SUM(1, "2")'
    assert machine_row["Chan ID"] == "@channel"
    assert analyst_row["internalName"] == "'" + machine_row["internalName"]
    assert analyst_row["Chan ID"] == "'" + machine_row["Chan ID"]
    assert float(analyst_row["V_diff"]) == pytest.approx(-0.6)


def test_spreadsheet_output_cannot_alias_machine_output(tmp_path: Path) -> None:
    output = tmp_path / "same.csv"
    output.write_text("keep", encoding="utf-8")
    with pytest.raises(SystemExit, match="Spreadsheet output must differ"):
        batch.main(["--output", str(output), "--spreadsheet-output", str(output)])
    assert output.read_text(encoding="utf-8") == "keep"
