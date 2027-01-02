"""Check the retained diagnostic register without requiring the sibling solver."""

import csv
from collections import Counter

import pytest

from run_hy8 import extract_shapedb_profiles
from scripts.arch_circles import circle_area_m2
from scripts.audit_shapedb_profiles import residual_pct
from scripts.compare_native_arch_cases import CASES, CATALOGUE


def test_arch_register_matches_every_source_and_planned_selection() -> None:
    with CATALOGUE.with_name("arch_register.csv").open(encoding="utf-8", newline="") as stream:
        records = list(csv.DictReader(stream))
    native = {(case.table_path, case.row): case.case_id for case in CASES}
    groups = {}
    flagged = set()
    for row, record in zip(extract_shapedb_profiles(CATALOGUE), records, strict=True):
        key = (row.table_path, row.row_index_zero_based)
        assert (record["table_path"], int(record["row"])) == key
        assert record["native_case"] == native.pop(key, "")
        assert record["source_flags"] == "|".join(row.geometry_flags)
        assert record["nominal_flags"] == "|".join(row.reconciliation_flags)
        if row.upper_m:
            assert int(record["profile_group"]) == groups.setdefault((row.upper_m, row.lower_m), len(groups) + 1)
        if record["classification"] in {"area_only", "dimension_only", "dimension_and_area"}:
            flagged.add(record["profile_group"])
        if row.geometry_usable:
            assert record["pchip_reverses_x"] == "False"
        for field, value in (("linear_area_pct", row.linear_area_m2), ("circle_area_pct", circle_area_m2(row))):
            expected = residual_pct(value, row.nominal_area_m2)
            if expected is None:
                assert record[field] == ""
            else:
                assert float(record[field]) == pytest.approx(expected, abs=5.01e-7)
    assert not native
    assert len(flagged) == 314
    assert Counter(r["classification"] for r in records) == {
        "area_only": 240,
        "dimension_only": 16,
        "dimension_and_area": 142,
        "within_screen": 379,
        "pipe_arch": 226,
        "excluded_wall": 1,
        "excluded_source": 10,
    }
    assert sum(r["tangent_status"] not in {"", "within_screen"} for r in records) == 53
