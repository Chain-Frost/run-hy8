"""HY-8 project container that holds multiple crossings."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from loguru import logger

from ..classes_references import UnitSystem
from ..type_helpers import RoadwayOvertoppingPolicy, coerce_enum
from .base import Validatable, crossing_list, normalize_sequence
from .culvert_crossing import CulvertCrossing

if TYPE_CHECKING:
    from ..hydraulics import HydraulicsResult

if TYPE_CHECKING:
    from ..executor import Hy8Executable


@dataclass(slots=True)
class Hy8Project(Validatable):
    """A full HY-8 project containing one or more crossings.

    ``units`` specifies the authored lengths and discharges. The optional
    ``display_units`` overrides only the HY-8 project display flag; omitting it
    preserves the historical behaviour of displaying the authored units.
    """

    title: str = ""
    designer: str = ""
    notes: str = ""
    units: UnitSystem = UnitSystem.SI
    exit_loss_option: int = 0
    crossings: list[CulvertCrossing] = field(default_factory=crossing_list)
    display_units: UnitSystem | None = field(default=None, kw_only=True)

    @property
    def effective_display_units(self) -> UnitSystem:
        """Return the display selection, falling back to the authored units."""
        return self.units if self.display_units is None else self.display_units

    @staticmethod
    def project_timestamp_hours() -> float:
        """HY-8 expects the project date as hours since epoch."""
        return datetime.now(tz=UTC).timestamp() / 3600.0

    def describe(self) -> str:
        """Return a short, human-readable description of the project."""
        return f"Hy8Project(title={self.title or '<untitled>'}, crossings={len(self.crossings)})"

    def __str__(self) -> str:
        return self.describe()

    def __repr__(self) -> str:
        return self.describe()

    def validate(self, prefix: str = "") -> list[str]:
        """Return a list of validation errors, or an empty list if the model is valid."""
        errors: list[str] = []
        if not isinstance(self.units, UnitSystem):  # pyright: ignore[reportUnnecessaryIsInstance]
            errors.append(f"{prefix}units must be a UnitSystem.")
        if self.display_units is not None and not isinstance(self.display_units, UnitSystem):  # pyright: ignore[reportUnnecessaryIsInstance]
            errors.append(f"{prefix}display_units must be a UnitSystem or None.")
        if not self.crossings:
            errors.append(f"{prefix}At least one crossing is required.")
        for index, crossing in enumerate(self.crossings, start=1):
            crossing_prefix: str = f"{prefix}Crossing #{index} ({crossing.name}): "
            errors.extend(crossing.validate(crossing_prefix))
        return errors

    def add_crossing(self, crossing: CulvertCrossing | None = None) -> CulvertCrossing:
        """Add a crossing to the project."""
        if crossing is None:
            crossing = CulvertCrossing(name=f"Crossing {len(self.crossings) + 1}")
        self.crossings.append(crossing)
        logger.debug(
            "Added crossing {crossing} to project {project}",
            crossing=crossing.name,
            project=self.title or "<untitled>",
        )
        return crossing

    def flow_values(self) -> Sequence[list[float]]:
        """Return a sequence of flow value lists for each crossing."""
        return [crossing.flow.sequence() for crossing in self.crossings]

    def hw_from_q(
        self,
        q: float,
        *,
        hy8: Hy8Executable | Path | None = None,
        workspace: Path | None = None,
        keep_files: bool = False,
        roadway_overtopping: RoadwayOvertoppingPolicy = RoadwayOvertoppingPolicy.ERROR,
    ) -> OrderedDict[str, HydraulicsResult]:
        """Return per-crossing headwater elevations by running HY-8 for the specified discharge."""
        from ..hydraulics import project_hw_from_q

        logger.info(
            "Project {project} running hw_from_q for flow {flow:.4f}", project=self.title or "<untitled>", flow=q
        )
        results: OrderedDict[str, HydraulicsResult] = project_hw_from_q(
            project=self,
            q=q,
            hy8=hy8,
            workspace=workspace,
            keep_files=keep_files,
            roadway_overtopping=roadway_overtopping,
        )
        logger.debug(
            "Project hw_from_q complete for flow {flow:.4f} across {count} crossings",
            flow=q,
            count=len(results),
        )
        return results

    def q_from_hw(
        self,
        hw: float,
        *,
        q_hint: float | None = None,
        hy8: Hy8Executable | Path | None = None,
        workspace: Path | None = None,
        keep_files: bool = False,
        roadway_overtopping: RoadwayOvertoppingPolicy = RoadwayOvertoppingPolicy.ERROR,
    ) -> OrderedDict[str, HydraulicsResult]:
        """Return per-crossing discharges for a requested headwater."""
        from ..hydraulics import project_q_from_hw

        logger.info(
            "Project {project} running q_from_hw for HW {headwater:.4f}",
            project=self.title or "<untitled>",
            headwater=hw,
        )
        results: OrderedDict[str, HydraulicsResult] = project_q_from_hw(
            project=self,
            hw=hw,
            q_hint=q_hint,
            hy8=hy8,
            workspace=workspace,
            keep_files=keep_files,
            roadway_overtopping=roadway_overtopping,
        )
        logger.debug(
            "Project q_from_hw complete for HW {headwater:.4f} across {count} crossings",
            headwater=hw,
            count=len(results),
        )
        return results

    def q_for_hwd(
        self,
        hw_d_ratio: float,
        *,
        q_hint: float | None = None,
        hy8: Hy8Executable | Path | None = None,
        workspace: Path | None = None,
        keep_files: bool = False,
        roadway_overtopping: RoadwayOvertoppingPolicy = RoadwayOvertoppingPolicy.ERROR,
    ) -> OrderedDict[str, HydraulicsResult]:
        """Return per-crossing discharges for a headwater-to-diameter ratio (optionally seeded by q_hint)."""
        from ..hydraulics import project_q_for_hwd

        logger.info(
            "Project {project} running q_for_hwd for ratio {ratio:.4f}",
            project=self.title or "<untitled>",
            ratio=hw_d_ratio,
        )
        results: OrderedDict[str, HydraulicsResult] = project_q_for_hwd(
            project=self,
            hw_d_ratio=hw_d_ratio,
            q_hint=q_hint,
            hy8=hy8,
            workspace=workspace,
            keep_files=keep_files,
            roadway_overtopping=roadway_overtopping,
        )
        logger.debug(
            "Project q_for_hwd complete for ratio {ratio:.4f} across {count} crossings",
            ratio=hw_d_ratio,
            count=len(results),
        )
        return results

    def to_dict(self) -> dict[str, Any]:
        """Return a dictionary representation of the project."""
        data: dict[str, Any] = {
            "title": self.title,
            "designer": self.designer,
            "notes": self.notes,
            "units": self.units.name,
            "exit_loss_option": self.exit_loss_option,
            "crossings": [crossing.to_dict() for crossing in self.crossings],
        }
        if self.display_units is not None:
            data["display_units"] = self.display_units.name
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Hy8Project:
        """Create a Hy8Project from a dictionary."""
        display_units: object = data.get("display_units")
        return cls(
            title=data.get("title", ""),
            designer=data.get("designer", ""),
            notes=data.get("notes", ""),
            units=coerce_enum(UnitSystem, data.get("units"), default=UnitSystem.SI),
            exit_loss_option=int(data.get("exit_loss_option", 0)),
            display_units=None if display_units is None else UnitSystem.from_label(display_units),
            crossings=[
                CulvertCrossing.from_dict(cast(Mapping[str, Any], raw))
                for raw in normalize_sequence(data.get("crossings"))
                if isinstance(raw, Mapping)
            ],
        )
