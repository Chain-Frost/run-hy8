# Arch discrepancy register

The [row register](https://github.com/Chain-Frost/run-hy8/blob/feat/pipe-arch/reference_docs/catalogue/arch_register.csv)
retains every HY-8 8.0.1.2 ShapeDB selection from the
[geometry audit](shapedb_geometry_audit.md). Use the exact table path and
zero-based row to identify a selection. Equal profile groups have identical
sampled upper and lower coordinates. A blank field means the comparison or
link is unavailable. A native case ID identifies a planned comparison only.

Of 788 non-pipe rows, ten have source exclusions and one has an unsupported
wall ledge. Of the 777 remaining, 379 pass the original screen. The other
398 rows represent 314 distinct profiles. Area alone flags 240 rows, span
or rise alone flags 16, and both criteria flag 142. The classification
always uses the original samples and linear area. Percent errors are
100 times (measured / nominal − 1). The 0.5% absolute screen is applied
before display rounding. It does not establish hydraulic accuracy.

## Interpolation experiment (ARC-15 and ARC-18)

Counts below show areas outside the screen. The last column counts
profiles where the cubic spline goes backwards horizontally on at least
one envelope, regardless of area error.

| Family | Rows | Linear | PCHIP | Cubic | Cubic reversals |
| --- | ---: | ---: | ---: | ---: | ---: |
| Corrugated open bottom | 120 | 62 | 60 | 62 | 24 |
| Concrete open bottom | 319 | 69 | 319 | 298 | 303 |
| Aluminium box | 85 | 14 | 1 | 2 | 10 |
| Steel box | 129 | 129 | 129 | 129 | 7 |
| High profile | 72 | 60 | 0 | 4 | 54 |
| Low profile | 52 | 48 | 24 | 22 | 0 |
| Total | 777 | 382 | 533 | 517 | 398 |

For each envelope, interpolate x and y against cumulative chord length
to retain vertical segments. Compare shape-preserving PCHIP with a
not-a-knot cubic spline. Integrate y dx along the roof and subtract the
bed integral. Three-point Gauss–Legendre quadrature integrates the degree-five
product exactly up to roundoff on each interval. Test the minimum horizontal
derivative at endpoints and interior minima against −1e−10. Signed areas
with reversals are retained to show why a small area residual can be
misleading. Even a monotone x coordinate does not rule out envelope crossings.
The 398 cubic reversals and 398 original flags are different sets.

The [dimension evidence](arch_dimension_evidence.md) shows why a universal
smoothing rule fails, particularly for concrete. The independent
[circular reconstruction](arch_circles.md) passes the geometry checks
and area screen for 70 of 72 high-profile rows. Both row 18 selections
fail the bottom-width check. All 52 low-profile lower envelopes fail the
circular check, even where the upper curve recovers the missing width.
Rejected circular areas stay blank.

The separate 226 pipe arches include 225 measurable linear areas (97
outside the screen), 224 usable curve pairs (83 PCHIP and 86 cubic
departures, 217 cubic reversals) and 224 feasible tangent models.
The original 53 tangent exceptions comprise 44 area departures, seven
additional span departures and two infeasible constructions. See the
[pipe and hydraulic sensitivity study](https://github.com/Chain-Frost/ryan-culverts/blob/4f6aea02973d6ee64ba5e7966388051c82abda71/docs/research/arch_sensitivity.md)
for the separate B-constrained experiment. No alternative interpolator
or fitted circle changes production geometry.

## Reproduce

Use both draft PR checkouts on `feat/pipe-arch` side by side. From run-hy8
in an isolated Python environment run the following commands.

```console
python -m pip install -e ../ryan-culverts -e ".[audit]"
python -m scripts.arch_register --check
```

Omit `--check` to regenerate after reviewing the source and numerical
assumptions. The offline generator uses NumPy and SciPy. The ordinary
regression test checks the retained source identities, flags, profile
groups, linear and circular results, totals and native selection links
without requiring the sibling checkout. Follow the
[native procedure](work/native-arch-comparison.md) before accepting
any hydraulic interpretation.
