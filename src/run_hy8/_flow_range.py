"""HY-8 discharge card units and precision."""

from math import isfinite

from .classes_references import UnitSystem
from .units import cms_to_cfs


def flow_to_cfs(value: float, *, units: UnitSystem) -> float:
    """Convert the authored discharge to HY-8's cfs storage units."""
    return cms_to_cfs(value) if units is UnitSystem.SI else value


def format_card_decimal(value: float) -> str:
    """Format a decimal value with the precision of a HY-8 input card."""
    return f"{float(value):.6f}"


def validate_flow_range_precision(
    minimum: float,
    design: float,
    maximum: float,
    *,
    units: UnitSystem = UnitSystem.SI,
) -> None:
    """Require a valid min/design/max range that stays distinct in native HY-8 cards.

    Pass authored units (m³/s for SI, cfs for English). Display units have no
    effect on the six-decimal cfs representation. Raises ValueError on an
    invalid or unrepresentable range.
    """
    if not isinstance(units, UnitSystem):  # pyright: ignore[reportUnnecessaryIsInstance]
        msg = "Flow range units must be a UnitSystem."
        raise ValueError(msg)  # noqa: TRY004 - match project validation errors
    if not 0 <= minimum < design < maximum or not isfinite(maximum):
        msg = "Min/Design/Max flows must be finite, non-negative, and strictly increasing."
        raise ValueError(msg)
    stored = [float(format_card_decimal(flow_to_cfs(value, units=units))) for value in (minimum, design, maximum)]
    if not stored[0] < stored[1] < stored[2] or not isfinite(stored[2]):
        msg = "Min/Design/Max flows must remain finite and strictly increasing at HY-8's six-decimal cfs precision."
        raise ValueError(msg)
