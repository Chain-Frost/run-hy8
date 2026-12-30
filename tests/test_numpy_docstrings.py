"""Check the scoped NumPy API reference and its offline report example."""

from __future__ import annotations

import doctest
import inspect
import re
from dataclasses import fields
from pathlib import Path

import pytest

from run_hy8 import HydraulicsResult, parse_rst

DOCS = Path(__file__).resolve().parents[1] / "docs"
RESULT_TYPE = "run_hy8.hydraulics.HydraulicsResult"
PILOT = (
    "run_hy8.models.CulvertCrossing.hw_from_q",
    "run_hy8.models.CulvertCrossing.q_from_hw",
    "run_hy8.models.CulvertCrossing.q_for_hwd",
    "run_hy8.models.Hy8Project.hw_from_q",
    "run_hy8.models.Hy8Project.q_from_hw",
    "run_hy8.models.Hy8Project.q_for_hwd",
    "run_hy8.reader.culvert_dataframe",
    "run_hy8.reader.load_project_from_hy8",
    "run_hy8.results.parse_rst",
    "run_hy8.results.parse_rst_with_units",
    "run_hy8.results.parse_rsql",
    "run_hy8.results.parse_rsql_with_units",
)
CHECKS = {
    "GL06",
    "GL07",
    "GL08",  # Present docstrings with recognized and ordered NumPy sections.
    "PR01",
    "PR02",
    "PR03",
    "PR04",
    "PR05",
    "PR06",
    "PR07",
    "PR08",
    "PR09",
    "PR10",
    "RT01",
    "RT02",
    "RT03",
    "RT04",
    "RT05",
    "YD01",
    "SA02",
    "SA03",
    "SA04",
}


def findings(name: str) -> list[tuple[str, str]]:
    # Compatibility lanes install pytest without the development extra.
    validator = pytest.importorskip("numpydoc.validate")
    return [(code, message) for code, message in validator.validate(name)["errors"] if code in CHECKS]


@pytest.mark.parametrize("name", PILOT)
def test_numpy_docstring(name: str) -> None:
    assert findings(name) == []


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("path : Path", "other : Path", {"PR01", "PR02"}),
        ("Returns\n-------", "Outcomes\n--------", {"GL06", "RT01"}),
    ],
)
def test_validator_rejects_malformed_public_docstrings(
    monkeypatch: pytest.MonkeyPatch, old: str, new: str, expected: set[str]
) -> None:
    assert parse_rst.__doc__ is not None
    docstring = inspect.cleandoc(parse_rst.__doc__)
    assert old in docstring
    monkeypatch.setattr(parse_rst, "__doc__", docstring.replace(old, new))
    if "GL06" in expected:
        with pytest.warns(UserWarning, match="Unknown section Outcomes"):
            problems = findings("run_hy8.results.parse_rst")
    else:
        problems = findings("run_hy8.results.parse_rst")
    assert expected <= {code for code, _ in problems}


def test_validator_rejects_an_absent_docstring(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(parse_rst, "__doc__", None)
    assert {code for code, _ in findings("run_hy8.results.parse_rst")} == {"GL08"}


def test_result_documents_all_attributes() -> None:
    docscrape = pytest.importorskip("numpydoc.docscrape")
    # This dataclass documents its constructor fields under Attributes.
    assert not {code for code, _ in findings(RESULT_TYPE)} & {"GL06", "GL07", "GL08"}
    attributes = docscrape.get_doc_object(HydraulicsResult)["Attributes"]
    assert [attribute.name for attribute in attributes] == [field.name for field in fields(HydraulicsResult)]
    assert all(attribute.type and attribute.desc for attribute in attributes)


def test_numpy_rendering_is_limited_to_pilot() -> None:
    api_reference = (DOCS / "api.md").read_text(encoding="utf-8")
    rendered = re.findall(r"^::: (\S+)\n(?:(?: +[^\n]+)\n)*? +docstring_style: numpy$", api_reference, re.MULTILINE)
    assert sorted(rendered) == sorted((*PILOT, RESULT_TYPE))
    assert "docstring_style: google" in (DOCS.parent / "mkdocs.yml").read_text(encoding="utf-8")


def test_offline_headwater_example() -> None:
    guide = DOCS / "headwater_helpers.md"
    result = doctest.testfile(str(guide), module_relative=False, encoding="utf-8", report=False)
    assert result.failed == 0
    assert result.attempted > 0
