"""Rebuild the offline arch and box CSV resources from the audited export."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "reference_docs" / "catalogue" / "catalogue_sizes.csv"
PACKAGE = ROOT / "src" / "run_hy8"
# Original CSV digest from the 8.0.1.2 extraction manifest before Git LF normalisation.
SOURCE_SHA256 = "13ee7723d0e32ac21de187a9be16ee67d68f922b3d26d15df8556a6e8e22a947"
COMMON = ("table_path", "row_index_zero_based", "Span", "Rise", "Area")


def generate() -> None:
    """Copy the selected native fields in original order without rounding."""
    source = SOURCE.read_text(encoding="utf-8")
    if hashlib.sha256(source.replace("\n", "\r\n").encode()).hexdigest() != SOURCE_SHA256:
        msg = "Unexpected size export. Review source units, fields and provenance before regenerating."
        raise ValueError(msg)
    rows = list(csv.DictReader(io.StringIO(source)))
    raw = SOURCE.with_name("shape_catalogue.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != "8358ae3a5ef6d14fef95625107bacfdeb3112a59152b0d4e4a186db23a7ab6df":
        msg = "Unexpected ShapeDB node export. Review secondary dimensions."
        raise ValueError(msg)
    nodes = json.loads(raw)["nodes"]
    # The named size export omits secondary inch components.
    dimensions = ("Span 2", "Rise 2", "Max Span 2", "Bottom Span 2")
    for row in rows:
        for field in dimensions:
            key = f"{row['table_path']}/Parameters/{field}"
            if key + "/Data" in nodes:
                if nodes[key + "/English Units"]["values"] != ["in"]:
                    msg = f"Expected an inch component for {key}"
                    raise ValueError(msg)
                row[field] = nodes[key + "/Data"]["values"][int(row["row_index_zero_based"])]
    for filename, prefixes, fields in (
        ("_pipe_arch_catalogue.csv", ("/Pipe Arch/",), (*COMMON, "Mannings n", "Br", "Tr", "Cr", "B")),
        (
            "_arch_box_catalogue.csv",
            (
                "/Arch, Open Bottom/",
                "/Concrete Open-Bottom Arch/",
                "/High-Profile Arch/",
                "/Low-Profile Arch/",
                "/Metal Box/",
            ),
            (*COMMON, "Span To Rise", "Notes", "Max Span", "Bottom Span", *dimensions),
        ),
    ):
        with (PACKAGE / filename).open("w", encoding="utf-8", newline="") as output:
            writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
            writer.writeheader()
            writer.writerows(row for row in rows if row["table_path"].startswith(prefixes))


if __name__ == "__main__":
    generate()
