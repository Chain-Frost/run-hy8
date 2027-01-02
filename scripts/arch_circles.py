"""Experimental circular-arc reconstruction for High- and Low-Profile ShapeDB rows."""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass, replace
from pathlib import Path

from run_hy8.shapedb_profiles import ShapeDBProfile, extract_shapedb_profiles

_CROWN_JOIN = math.radians(50)
_SAMPLE_TOLERANCE_M = 0.0061  # Twice the ShapeDB 0.01 ft station rounding.
_DIMENSION_TOLERANCE_M = 0.0254  # One inch for catalogue dimensions.
_HIGH = "High-Profile Arch"
_LOW = "Low-Profile Arch"


@dataclass(frozen=True)
class Arc:
    x: float
    y: float
    radius: float
    start: float
    end: float

    def point(self, angle: float) -> tuple[float, float]:
        return self.x + self.radius * math.cos(angle), self.y + self.radius * math.sin(angle)

    def area_under(self) -> float:
        """Integrate y dx along the right half from crown to right bed edge."""
        start, end = self.start, self.end
        sweep = start - end
        sine_squared = sweep / 2 - (math.sin(2 * start) - math.sin(2 * end)) / 4
        return self.y * self.radius * (math.cos(end) - math.cos(start)) + self.radius**2 * sine_squared

    def distance(self, x: float, y: float) -> float:
        dx, dy = x - self.x, y - self.y
        angle = math.atan2(dy, dx)
        if self.end <= angle <= self.start:
            return abs(math.hypot(dx, dy) - self.radius)
        return min(math.hypot(x - px, y - py) for px, py in (self.point(self.start), self.point(self.end)))


@dataclass(frozen=True)
class ArchReconstruction:
    area_m2: float
    max_span_m: float
    bottom_span_m: float
    rise_m: float
    upper_sample_distance_m: float
    lower_sample_distance_m: float
    arcs: tuple[Arc, ...]

    def area_past_side_station(self, sampled_span_m: float) -> float | None:
        """Return area in both Low-Profile side strips past the sampled width."""
        if len(self.arcs) != 2:
            return None
        side = self.arcs[-1]
        cosine = (sampled_span_m / 2 - side.x) / side.radius
        if cosine >= 1:
            return 0.0
        if cosine < math.cos(side.start):
            return None
        cutoff = math.acos(cosine)
        return 2 * replace(side, start=cutoff, end=max(-cutoff, side.end)).area_under()


def _radius_from_tangent(
    points: tuple[tuple[float, float], ...],
    tangent: tuple[float, float],
    normal: tuple[float, float],
) -> float:
    # Given a centre P - R*n, expand |Q - P + R*n|² = R² for each sample Q.
    dxdy = tuple((x - tangent[0], y - tangent[1]) for x, y in points)
    equations = tuple((2 * (dx * normal[0] + dy * normal[1]), -(dx**2 + dy**2)) for dx, dy in dxdy)
    weight = math.fsum(left**2 for left, _ in equations)
    return math.fsum(left * right for left, right in equations) / weight if weight else math.nan


def _refine_radii(
    rise: float,
    upper: tuple[tuple[float, float], ...],
    lower: tuple[tuple[float, float], ...],
    crown_radius: float,
    side_radius: float,
) -> tuple[float, float]:
    """Use a two-variable least-squares update on signed radial discrepancies."""
    nx, ny = math.cos(_CROWN_JOIN), math.sin(_CROWN_JOIN)

    def residuals(rt: float, rc: float) -> tuple[float, ...]:
        crown_y = rise - rt
        side_x = (rt - rc) * nx
        side_y = crown_y + (rt - rc) * ny
        join_x = rt * nx
        lower_x = side_x + rc - rt
        return tuple(
            math.hypot(x, y - crown_y) - rt if x <= join_x else math.hypot(x - side_x, y - side_y) - rc
            for x, y in upper
        ) + tuple(math.hypot(x - lower_x, y - side_y) - rt for x, y in lower if y > 0)

    step = 1e-5
    for _ in range(5):
        values = residuals(crown_radius, side_radius)
        a = tuple(
            (new - old) / step for new, old in zip(residuals(crown_radius + step, side_radius), values, strict=True)
        )
        b = tuple(
            (new - old) / step for new, old in zip(residuals(crown_radius, side_radius + step), values, strict=True)
        )
        aa = math.fsum(x * x for x in a)
        bb = math.fsum(y * y for y in b)
        ab = math.fsum(x * y for x, y in zip(a, b, strict=True))
        av = math.fsum(x * r for x, r in zip(a, values, strict=True))
        bv = math.fsum(y * r for y, r in zip(b, values, strict=True))
        determinant = aa * bb - ab * ab
        if determinant <= 0:
            break
        crown_radius += (ab * bv - bb * av) / determinant
        side_radius += (ab * av - aa * bv) / determinant
    return crown_radius, side_radius


def reconstruct_arch(profile: ShapeDBProfile) -> ArchReconstruction | None:
    """Fit tangent circles to both halves without using nominal width or area."""
    if (
        profile.family not in (_HIGH, _LOW)
        or not profile.geometry_usable
        or len(profile.upper_m) != len(profile.lower_m)
        or len(profile.upper_m) < 9
    ):
        return None

    # The central crown sample establishes the coordinate origin and crest.
    axis, rise = max(profile.upper_m, key=lambda point: point[1])
    upper = tuple((abs(x - axis), y) for x, y in profile.upper_m)
    lower = tuple((abs(x - axis), y) for x, y in profile.lower_m)
    outer = max(x for x, _ in upper)
    crown_points = tuple((x, y) for x, y in upper if 0 < x <= outer * 0.72)
    if len(crown_points) < 4:
        return None
    crown_radius = _radius_from_tangent(crown_points, (0, rise), (0, 1))
    if not math.isfinite(crown_radius) or crown_radius <= 0:
        return None

    crown = Arc(0, rise - crown_radius, crown_radius, math.pi / 2, _CROWN_JOIN)
    join_x, join_y = crown.point(_CROWN_JOIN)
    normal = (math.cos(_CROWN_JOIN), math.sin(_CROWN_JOIN))
    side_points = tuple((x, y) for x, y in upper if x > join_x + _SAMPLE_TOLERANCE_M)
    if len(side_points) < 4:
        return None
    side_radius = _radius_from_tangent(side_points, (join_x, join_y), normal)
    crown_radius, side_radius = _refine_radii(
        rise, upper, lower if profile.family == _HIGH else (), crown_radius, side_radius
    )
    crown = Arc(0, rise - crown_radius, crown_radius, math.pi / 2, _CROWN_JOIN)
    join_x, join_y = crown.point(_CROWN_JOIN)
    side_x, side_y = join_x - side_radius * normal[0], join_y - side_radius * normal[1]

    # In Contech's High-Profile section the two side centres share an
    # elevation and their arcs meet tangentially at the maximum span.
    lower_radius = crown_radius if profile.family == _HIGH else side_radius
    max_x = side_x + side_radius
    if not 0 < side_radius < crown_radius or not 0 < side_y < lower_radius or max_x <= 0:
        return None
    bed_angle = -math.asin(side_y / lower_radius)

    if profile.family == _LOW:
        arcs = (crown, Arc(side_x, side_y, side_radius, _CROWN_JOIN, bed_angle))
    else:
        arcs = (
            crown,
            Arc(side_x, side_y, side_radius, _CROWN_JOIN, 0),
            Arc(max_x - lower_radius, side_y, lower_radius, 0, bed_angle),
        )

    bed_x, _ = arcs[-1].point(bed_angle)
    if not 0 < bed_x < max_x:
        return None
    upper_distances = [min(arc.distance(x, y) for arc in arcs) for x, y in upper]
    lower_distances = []
    for x, y in lower:
        circle_distance = min(arc.distance(x, y) for arc in arcs)
        lower_distances.append(min(circle_distance, math.hypot(max(x - bed_x, 0), y)))
    return ArchReconstruction(
        area_m2=2 * math.fsum(arc.area_under() for arc in arcs),
        max_span_m=2 * max_x,
        bottom_span_m=2 * bed_x,
        rise_m=rise,
        upper_sample_distance_m=max(upper_distances),
        lower_sample_distance_m=max(lower_distances),
        arcs=arcs,
    )


def circle_area_m2(profile: ShapeDBProfile) -> float | None:
    """Return an experimental area only when the geometry and dimensions reconcile."""
    model = reconstruct_arch(profile)
    if (
        model is None
        or max(model.upper_sample_distance_m, model.lower_sample_distance_m) > _SAMPLE_TOLERANCE_M
        or profile.bottom_span_m is None
    ):
        return None
    dimension_errors = (
        abs(model.max_span_m - profile.nominal_span_m),
        abs(model.bottom_span_m - profile.bottom_span_m),
        abs(model.rise_m - profile.nominal_rise_m),
    )
    if max(dimension_errors) > _DIMENSION_TOLERANCE_M:
        return None
    return model.area_m2


def main() -> None:
    """Report every attempted reconstruction against the source catalogue."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        default=Path("reference_docs/catalogue/shape_catalogue.json"),
    )
    args = parser.parse_args()
    print(
        "family,material,row,screen_pass,span_residual_m,bottom_residual_m,"
        "upper_distance_m,lower_distance_m,area_residual_pct,additional_span_m,side_strip_area_m2"
    )
    for profile in extract_shapedb_profiles(args.source):
        if profile.family not in (_HIGH, _LOW):
            continue
        model = reconstruct_arch(profile)
        prefix = f"{profile.family},{profile.material},{profile.row_index_zero_based}"
        if model is None or profile.bottom_span_m is None or profile.sampled_span_m is None:
            print(f"{prefix},False,,,,,,,")
            continue
        strip_area = model.area_past_side_station(profile.sampled_span_m)
        strip_field = "" if strip_area is None else f"{strip_area:.6f}"
        print(
            f"{prefix},{circle_area_m2(profile) is not None},"
            f"{model.max_span_m - profile.nominal_span_m:.6f},"
            f"{model.bottom_span_m - profile.bottom_span_m:.6f},"
            f"{model.upper_sample_distance_m:.6f},{model.lower_sample_distance_m:.6f},"
            f"{100 * (model.area_m2 / profile.nominal_area_m2 - 1):.6f},"
            f"{model.max_span_m - profile.sampled_span_m:.6f},{strip_field}"
        )


if __name__ == "__main__":
    main()
