"""Shared provenance and resource reader for the offline ShapeDB tables."""

import csv
from collections.abc import Iterator
from importlib.resources import files
from io import StringIO

SHAPEDB_SHA256 = "2479e9444feaff529313e18a1b26fc2de4f6b6c541db58477da6bebc602164a7"
MATCH_TOLERANCE_M = 2e-6


def catalogue_rows(filename: str, expected_header: str) -> Iterator[list[str]]:
    """Reject reordered fields before interpreting positional native dimensions."""
    data = files("run_hy8").joinpath(filename).read_text(encoding="utf-8")
    reader = csv.reader(StringIO(data, newline=""))
    if next(reader, None) != expected_header.split(","):
        msg = f"Unexpected ShapeDB catalogue columns in {filename}."
        raise ValueError(msg)
    yield from reader
