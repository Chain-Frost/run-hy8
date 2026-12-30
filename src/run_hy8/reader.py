"""Parsers for reading HY-8 project files."""

from __future__ import annotations

import math
from _collections_abc import Iterable
from dataclasses import dataclass, fields
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING

from pandas.core.frame import DataFrame

from .classes_references import UnitSystem
from .inlet_configurations import resolve_v8_inlet_configuration
from .material_codes import material_from_hy8_v8_code
from .models import (
    CulvertBarrel,
    CulvertCrossing,
    FlowDefinition,
    Hy8Project,
    TailwaterDefinition,
)
from .type_helpers import (
    CulvertShape,
    FlowMethod,
    ImprovedInletEdgeType,
    InletType,
    RoadwayShape,
    RoadwaySurface,
    TailwaterType,
)
from .units import cfs_to_cms, feet_to_metres, weir_coefficient_to_si

if TYPE_CHECKING:
    import pandas as pd


def load_project_from_hy8(path: Path, *, preserve_display_units: bool = False) -> Hy8Project:
    """Read a supported HY-8 project file into a normalized SI model.

    Parameters
    ----------
    path : Path
        Path to the .hy8 file.
    preserve_display_units : bool, optional
        Retain the declared UNITS display flag. By default the reader ignores
        it. If the flag is absent, the display override remains unset.

    Returns
    -------
    Hy8Project
        Project with lengths in metres and discharges in m3/s in either display mode.

    Raises
    ------
    OSError
        If the file cannot be read.
    ValueError
        If the project is malformed or truncated, including invalid or duplicate
        display declarations when preserve_display_units is enabled.
    """
    parser: _Hy8Parser = _Hy8Parser.from_path(path=path)
    try:
        return parser.parse(preserve_display_units=preserve_display_units)
    except StopIteration as exc:
        msg = f"Unexpected end of HY-8 project {path}."
        raise ValueError(msg) from exc


@dataclass
class _Hy8Card:
    """Single HY-8 line split into a card key and payload."""

    key: str
    value: str

    def integer(self) -> int:
        """Parse a complete integer card, rejecting missing or trailing fields."""
        try:
            return int(self.value)
        except ValueError as exc:
            msg = f"Invalid integer for {self.key}: {self.value!r}."
            raise ValueError(msg) from exc

    def numbers(self, count: int) -> list[float]:
        """Read finite numeric fields without silently shifting positions."""
        fields = self.value.split()
        msg = f"Expected {count} finite values for {self.key}, found {self.value!r}."
        if len(fields) != count:
            raise ValueError(msg)
        try:
            values = [float(field) for field in fields]
        except ValueError as exc:
            raise ValueError(msg) from exc
        if not all(math.isfinite(v) for v in values):
            raise ValueError(msg)
        return values


class _Hy8CardStream:
    """A stream that iterates over HY-8 card/value pairs from a list of lines.

    This class handles splitting lines into a (key, value) tuple, skipping
    empty lines, and provides a push-back mechanism for more complex parsing.
    """

    def __init__(self, lines: list[str]) -> None:
        self._lines: list[str] = lines
        self._index = 0
        self._buffer: list[_Hy8Card] = []

    def next_card(self) -> _Hy8Card:
        """Return the next card from the stream.

        Raises:
            StopIteration: When all lines have been consumed.
        """
        if self._buffer:
            return self._buffer.pop()
        while self._index < len(self._lines):
            raw: str = self._lines[self._index]
            self._index += 1
            stripped: str = raw.strip()
            if not stripped:
                continue
            key, value = self._split_card(line=stripped)
            return _Hy8Card(key=key, value=value)
        raise StopIteration

    def push_back(self, card: _Hy8Card) -> None:
        """Push a card back onto the stream to be read again on the next call."""
        self._buffer.append(card)

    def read_block(self, end_marker: str) -> list[str]:
        """Consume raw lines until `end_marker` is encountered (exclusive)."""
        # This is used for multi-line text blocks like notes.
        contents: list[str] = []
        target: str = end_marker.strip().upper()
        while self._index < len(self._lines):
            raw: str = self._lines[self._index]
            self._index += 1
            stripped: str = raw.strip()
            if stripped.upper().startswith(target):
                # If the end marker line has trailing content, treat it as a new card.
                trailing: str = stripped[len(end_marker) :].strip()
                if trailing:
                    self._buffer.append(_Hy8Card(key=end_marker, value=trailing))
                break
            contents.append(raw.rstrip("\n"))
        return contents

    def skip_until(self, target: str) -> None:
        """Skip raw lines until one matches the provided target text."""
        goal: str = target.strip().upper()
        while self._index < len(self._lines):
            raw: str = self._lines[self._index]
            self._index += 1
            if raw.strip().upper() == goal:
                break

    @staticmethod
    def _split_card(line: str) -> tuple[str, str]:
        # The header card has a different format than all other cards.
        if line.startswith("HY8PROJECTFILE"):
            return "HY8PROJECTFILE", line.removeprefix("HY8PROJECTFILE").strip()
        parts: list[str] = line.split(sep=None, maxsplit=1)
        if len(parts) == 1:
            return parts[0], ""
        return parts[0], parts[1]


class _Hy8Parser:
    """Stateful parser that converts HY-8 cards into Hy8Project instances."""

    def __init__(self, lines: Iterable[str], source: Path | None = None) -> None:
        self._lines: list[str] = list(lines)
        self._stream = _Hy8CardStream(lines=self._lines)
        self._source: Path | None = source

    @classmethod
    def from_path(cls, path: Path) -> _Hy8Parser:
        """Create a parser instance from a file path."""
        text: str = path.read_text(encoding="utf-8-sig")
        return cls(text.splitlines(), source=path)

    def parse(self, *, preserve_display_units: bool = False) -> Hy8Project:
        """Parse the entire file stream and return a complete Hy8Project."""
        project = Hy8Project()
        self._consume_header()
        expected_crossings: int | None = None
        while True:
            card: _Hy8Card = self._stream.next_card()
            if card.key == "ENDPROJECTFILE":
                break
            if card.key == "UNITS":
                # The flag describes display only; all file data use English storage.
                if preserve_display_units:
                    if project.display_units is not None:
                        msg = "Duplicate UNITS display flag."
                        raise ValueError(msg)
                    project.display_units = self._parse_display_units(card)
                continue
            if card.key == "NUMCROSSINGS":
                expected_crossings = card.integer()
                continue
            if card.key == "STARTCROSSING":
                crossing: CulvertCrossing = self._parse_crossing(name=self._clean_string(raw=card.value))
                project.crossings.append(crossing)
                continue
            self._apply_project_card(project=project, card=card)
        if expected_crossings is not None and expected_crossings != len(project.crossings):
            msg = f"NUMCROSSINGS declared {expected_crossings}, found {len(project.crossings)}."
            raise ValueError(msg)
        # All values in the .hy8 file are in English units. After parsing, we
        # declare the project as SI, since all internal values have been converted.
        project.units = UnitSystem.SI
        return project

    @staticmethod
    def _parse_display_units(card: _Hy8Card) -> UnitSystem:
        """Parse an explicit, supported HY-8 v8 display flag."""
        flag = card.integer()
        for system in UnitSystem:
            if system.project_flag == flag:
                return system
        msg = f"Unsupported UNITS display flag: {flag}."
        raise ValueError(msg)

    def _consume_header(self) -> None:
        try:
            card: _Hy8Card = self._stream.next_card()
        except StopIteration as exc:  # pragma: no cover - defensive guard
            msg = "HY-8 file is empty."
            raise ValueError(msg) from exc
        if card.key != "HY8PROJECTFILE":
            msg = f"Expected HY8PROJECTFILE header, found '{card.key}'."
            raise ValueError(msg)
        try:
            version = float(card.value)
        except ValueError as exc:
            msg = f"Invalid HY-8 project version '{card.value}'."
            raise ValueError(msg) from exc
        if version != 80.0:
            msg = f"Unsupported HY-8 project version {card.value}; run-hy8 supports version 8 only."
            raise ValueError(msg)

    def _apply_project_card(self, project: Hy8Project, card: _Hy8Card) -> None:
        """Apply a card's value to the top-level Hy8Project object."""
        if card.key == "EXITLOSSOPTION":
            project.exit_loss_option = card.integer()
        elif card.key == "PROJTITLE":
            project.title = self._clean_string(raw=card.value)
        elif card.key == "PROJDESIGNER":
            project.designer = self._clean_string(raw=card.value)
        elif card.key == "STARTPROJNOTES":
            project.notes = self._collect_notes(inline_value=card.value, end_marker="ENDPROJNOTES")

    def _parse_crossing(self, name: str) -> CulvertCrossing:
        """Parse a block of cards between STARTCROSSING and ENDCROSSING."""
        crossing = CulvertCrossing(name=name or "Crossing")
        required = {"DISCHARGEMETHOD", "TAILWATERTYPE", "TWRATINGCURVE", "NUMRATINGCURVE", "CHANNELGEOMETRY"}
        declared_counts: dict[str, int] = {}
        pending_flow_values: tuple[list[float], list[str]] = ([], [])
        while True:
            card: _Hy8Card = self._stream.next_card()
            key: str = card.key
            value: str = card.value
            required.discard(key)
            if key == "ENDCROSSING":
                if required:
                    msg = f"Crossing '{name}' is missing required cards: {', '.join(sorted(required))}."
                    raise ValueError(msg)
                for label, actual in (
                    ("NUMSTATIONS", len(crossing.roadway.stations)),
                    ("NUMCULVERTS", len(crossing.culverts)),
                ):
                    if label in declared_counts and declared_counts[label] != actual:
                        msg = f"Crossing '{name}' {label} declared {declared_counts[label]}, found {actual}."
                        raise ValueError(msg)
                # User-defined flow values are collected during parsing but are
                # only finalized and applied to the model just before the crossing is returned.
                self._finalize_flow(crossing=crossing, data=pending_flow_values)
                return crossing
            if key == "STARTCROSSNOTES":
                crossing.notes = self._clean_string(raw=value)
            elif key == "DISCHARGERANGE":
                minimum, design, maximum = card.numbers(3)
                crossing.flow.minimum = self._flow_from_source(minimum)
                crossing.flow.design = self._flow_from_source(design)
                crossing.flow.maximum = self._flow_from_source(maximum)
            elif key == "DISCHARGEMETHOD":
                method_flag: int = card.integer()
                if method_flag == 0:
                    crossing.flow.method = FlowMethod.MIN_DESIGN_MAX
                elif method_flag == 1:
                    crossing.flow.method = FlowMethod.USER_DEFINED
                else:
                    msg = f"Crossing '{crossing.name}' uses unsupported flow method flag '{method_flag}'."
                    raise ValueError(msg)
            elif key == "DISCHARGEXYUSER":
                pending_flow_values = self._read_flow_values(expected=card.integer())
            elif key == "DISCHARGEXYUSER_Y":
                msg = f"Crossing '{name}' has more DISCHARGEXYUSER_Y records than declared."
                raise ValueError(msg)
            elif key == "TAILWATERTYPE":
                if card.integer() != TailwaterType.CONSTANT.value:
                    msg = f"Unsupported HY-8 TAILWATERTYPE '{value}' for crossing '{name}'. Only constant (6) is supported."
                    raise ValueError(msg)
                crossing.tailwater.tw_type = TailwaterType.CONSTANT
            elif key == "NUMRATINGCURVE":
                count = card.integer()
                if count < 1:
                    msg = f"Expected positive NUMRATINGCURVE for crossing '{name}'."
                    raise ValueError(msg)
                crossing.tailwater.rating_curve_entries = count
            elif key == "CHANNELGEOMETRY":
                tw: TailwaterDefinition = crossing.tailwater
                width, tw.sideslope, tw.channel_slope, tw.manning_n, invert = card.numbers(5)
                tw.bottom_width = self._length_from_source(width)
                tw.invert_elevation = self._length_from_source(invert)
            elif key == "TWRATINGCURVE":
                stage = card.numbers(4)[0]
                for _ in range(crossing.tailwater.rating_curve_entries - 1):
                    continuation = self._stream.next_card()
                    row = _Hy8Card(key, f"{continuation.key} {continuation.value}")
                    if row.numbers(4)[0] != stage:
                        msg = f"Crossing '{name}' has varying TWRATINGCURVE elevations with constant tailwater."
                        raise ValueError(msg)
                crossing.tailwater.constant_elevation = self._length_from_source(stage)
            elif key == "RATINGCURVE":
                self._stream.skip_until(target="END RATINGCURVE")
            elif key == "ROADWAYSHAPE":
                crossing.roadway.shape = RoadwayShape(card.integer())
            elif key == "ROADWIDTH":
                width = card.numbers(1)[0]
                crossing.roadway.width = self._length_from_source(width)
            elif key == "SURFACE":
                crossing.roadway.surface = self._roadway_surface(value=value)
            elif key == "WEIRCOEFF":
                crossing.roadway.discharge_coefficient = weir_coefficient_to_si(card.numbers(1)[0])
            elif key in {"ROADWAYSECDATA", "ROADWAYPOINT"}:
                station, elevation = card.numbers(2)
                crossing.roadway.stations.append(self._length_from_source(station))
                crossing.roadway.elevations.append(self._length_from_source(elevation))
            elif key == "STARTCULVERT":
                culvert: CulvertBarrel = self._parse_culvert(name=self._clean_string(raw=value))
                crossing.culverts.append(culvert)
            elif key in {"NUMCULVERTS", "NUMSTATIONS"}:
                declared_counts[key] = card.integer()
            elif key == "CROSSGUID":
                crossing.uuid = self._clean_string(raw=value)

    def _parse_culvert(self, name: str) -> CulvertBarrel:
        """Parse a block of cards between STARTCULVERT and ENDCULVERT."""
        culvert = CulvertBarrel(name=name)
        required = {"CULVERTSHAPE", "INLETTYPE", "BARRELDATA", "NUMBEROFBARRELS", "INVERTDATA"}
        material_code: int | None = None
        v8_inlet_index: int | None = None
        while True:
            card: _Hy8Card = self._stream.next_card()
            key: str = card.key
            value: str = card.value
            required.discard(key)
            if key == "ENDCULVERT":
                if required:
                    msg = f"Culvert '{name}' is missing required cards: {', '.join(sorted(required))}."
                    raise ValueError(msg)
                if material_code is None:
                    msg = f"Culvert '{name}' is missing the HY-8 v8 CULVERTMATERIAL card."
                    raise ValueError(msg)
                culvert.material = material_from_hy8_v8_code(culvert.shape, material_code)
                if v8_inlet_index is None:
                    msg = f"Culvert '{name}' is missing the HY-8 v8 INLETEDGETYPE71 card."
                    raise ValueError(msg)
                culvert.inlet_configuration = resolve_v8_inlet_configuration(
                    shape=culvert.shape,
                    material=culvert.material,
                    inlet_type=culvert.inlet_type,
                    v8_index=v8_inlet_index,
                )
                return culvert
            if key == "CULVERTSHAPE":
                culvert.shape = self._culvert_shape(card.integer())
            elif key == "CULVERTMATERIAL":
                material_code = card.integer()
            elif key == "INLETTYPE":
                culvert.inlet_type = self._inlet_type(card.integer())
            elif key == "INLETEDGETYPE":
                # Required by the v8 file grammar but obsolete for selecting
                # current shape/material-specific inlet configurations.
                # See docs/hy8_v8_inlet_configurations.md for probe evidence.
                continue
            elif key == "INLETEDGETYPE71":
                v8_inlet_index = card.integer()
            elif key == "IMPINLETEDGETYPE":
                culvert.improved_inlet_edge_type = self._improved_inlet_edge_type(card.integer())
            elif key == "BARRELDATA":
                span, rise, culvert.manning_n_top, culvert.manning_n_bottom = card.numbers(4)
                culvert.span = self._length_from_source(span)
                culvert.rise = self._length_from_source(rise)
            elif key == "NUMBEROFBARRELS":
                culvert.number_of_barrels = card.integer()
            elif key == "INVERTDATA":
                inlet_station, inlet_invert, outlet_station, outlet_invert = card.numbers(4)
                culvert.inlet_invert_station = self._length_from_source(inlet_station)
                culvert.inlet_invert_elevation = self._length_from_source(inlet_invert)
                culvert.outlet_invert_station = self._length_from_source(outlet_station)
                culvert.outlet_invert_elevation = self._length_from_source(outlet_invert)
            elif key == "ROADCULVSTATION":
                station = card.numbers(1)[0]
                culvert.roadway_station = self._length_from_source(station)
            elif key == "BARRELSPACING":
                spacing = card.numbers(1)[0]
                culvert.barrel_spacing = self._length_from_source(spacing)
            elif key == "STARTCULVNOTES":
                culvert.notes = self._collect_notes(inline_value=value, end_marker="ENDCULVNOTES")

    def _collect_notes(self, inline_value: str, *, end_marker: str) -> str:
        """Collect a multi-line block of text, like project or culvert notes."""
        lines: list[str] = []
        inline: str = self._clean_string(raw=inline_value)
        if inline:
            lines.append(inline)
        lines.extend(self._stream.read_block(end_marker))
        text: str = "\n".join(line.strip() for line in lines if line.strip())
        return text

    def _finalize_flow(self, crossing: CulvertCrossing, data: tuple[list[float], list[str]]) -> None:
        """Apply the collected user-defined flow values to the crossing's flow definition."""
        user_values, labels = data
        flow: FlowDefinition = crossing.flow
        if flow.method is FlowMethod.MIN_DESIGN_MAX:
            # GUI projects retain inactive user-flow tables (often two zeros).
            # DISCHARGERANGE is authoritative for the selected range method.
            flow.user_values = [flow.minimum, flow.design, flow.maximum]
            flow.user_value_labels = []
            return
        if flow.method is FlowMethod.USER_DEFINED:
            flow.user_values = list(user_values)
            flow.user_value_labels = list(labels) if labels else []
            return
        msg = f"Crossing '{crossing.name}' uses unsupported flow method '{flow.method.value}'."
        raise ValueError(msg)

    def _read_flow_values(self, expected: int) -> tuple[list[float], list[str]]:
        """Read a sequence of user-defined flow values and their optional labels."""
        if expected < 0:
            msg = "DISCHARGEXYUSER count cannot be negative."
            raise ValueError(msg)
        values: list[float] = []
        labels: list[str] = []
        for index in range(expected):
            card = self._stream.next_card()
            if card.key != "DISCHARGEXYUSER_Y":
                msg = f"Expected DISCHARGEXYUSER_Y {index + 1} of {expected}, found {card.key}."
                raise ValueError(msg)
            values.append(self._flow_from_source(card.numbers(1)[0]))
            label = self._stream.next_card()
            if label.key == "DISCHARGEXYUSER_NAME":
                labels.extend([""] * (index - len(labels)))
                labels.append(self._clean_string(raw=label.value))
            else:
                self._stream.push_back(label)
        if labels:
            labels.extend([""] * (expected - len(labels)))
        return values, labels

    def _length_from_source(self, value: float) -> float:
        """Convert a length value from feet (in the file) to meters (in the model)."""
        return feet_to_metres(value)

    def _flow_from_source(self, value: float) -> float:
        """Convert a flow value from cfs (in the file) to cms (in the model)."""
        return cfs_to_cms(value)

    @staticmethod
    def _clean_string(raw: str) -> str:
        """Strip whitespace and remove surrounding quotes from a string value."""
        text: str = raw.strip()
        if len(text) >= 2 and text.startswith('"') and text.endswith('"'):
            text = text[1:-1]
        return text.strip()

    @staticmethod
    def _roadway_surface(value: str) -> RoadwaySurface:
        try:
            return RoadwaySurface(value=int(value))
        except ValueError as exc:
            msg = f"Unsupported HY-8 roadway surface '{value}'."
            raise ValueError(msg) from exc

    @staticmethod
    def _culvert_shape(index: int) -> CulvertShape:
        try:
            return CulvertShape(value=index)
        except ValueError as exc:
            msg = f"Unsupported HY-8 v8 culvert shape code {index}."
            raise ValueError(msg) from exc

    @staticmethod
    def _inlet_type(index: int) -> InletType:
        try:
            return InletType(value=index)
        except ValueError as exc:
            msg = f"Unsupported HY-8 v8 inlet type code {index}."
            raise ValueError(msg) from exc

    @staticmethod
    def _improved_inlet_edge_type(index: int) -> ImprovedInletEdgeType:
        try:
            return ImprovedInletEdgeType(value=index)
        except ValueError as exc:
            msg = f"Unsupported HY-8 v8 improved inlet edge code {index}."
            raise ValueError(msg) from exc


def culvert_dataframe(project: Hy8Project) -> pd.DataFrame:
    """Tabulate the culvert barrels in a project.

    Parameters
    ----------
    project : Hy8Project
        Project containing the crossings and barrels to tabulate.

    Returns
    -------
    pandas.DataFrame
        One row per barrel, with geometry in the input model units. A nonempty
        table is sorted and indexed by crossing and culvert name. Enum fields
        include a separate display-label column with a _name suffix.
    """
    # This function requires pandas, which is an optional dependency.
    # in python 3.15, add this as lazy loading?
    import pandas as pd

    rows: list[dict[str, object]] = []
    excluded_fields: set[str] = {"name", "inlet_edge_type", "inlet_edge_type71"}
    barrel_fields = [
        field
        for field in fields(class_or_instance=CulvertBarrel)
        if field.name not in excluded_fields and not field.name.startswith("_")
    ]
    for crossing in project.crossings:
        for culvert in crossing.culverts:
            row: dict[str, object] = {"crossing": crossing.name, "culvert": culvert.name}
            for field in barrel_fields:
                value = getattr(culvert, field.name)
                if isinstance(value, Enum):
                    row[field.name] = value.value
                    label: str = getattr(value, "label", value.name.replace("_", " ").title())
                    row[f"{field.name}_name"] = label
                else:
                    row[field.name] = value
            rows.append(row)
    df = pd.DataFrame(rows)
    if not df.empty:
        df: DataFrame = df.set_index(["crossing", "culvert"]).sort_index()
    return df
