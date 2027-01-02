# Circular-arc evidence for High- and Low-Profile Arches

The tangent-circle experiment reconciles 70 of 72 High-Profile ShapeDB rows.
For Low-Profile Arch, the experiment explains the width shortfall in all
eight flagged rows. The fitted circles agree with the upper samples and
leave a systematic discrepancy with the lower samples. These are
geometric comparisons for HY-8 8.0.1.2. Establishing how the executable
interpolates these sections and treats the bed requires native runs.

## Independent section drawings

The Contech *Steel and Aluminum Structural Plate Design Guidelines* show
the two arch families as symmetric open-bottom sections dimensioned to the
inside corrugation crests. The crown meets the shoulder at a 40° angle from
vertical. The Low-Profile side continues below the horizontal through
maximum span. The High-Profile side changes radius at that horizontal
tangency. The tabulated High-Profile lower side radius equals the crown
radius. See [steel Low-Profile Table 55, printed p. 83][contech-low],
[steel High-Profile Tables 57–58, pp. 85–86][contech-high] and
[aluminum Tables 63–64, pp. 92–93][contech-aluminum].

Three identifiable steel examples compare the published dimensions with
the source-derived fit. The table gives radii and area in the units used by
the guide. ShapeDB row indices are zero-based and apply to both materials,
which share the sampled coordinates. The matching rows support the
manufacturer topology and include a case where the manufacturer's area
agrees with the fit and disagrees with ShapeDB.

| ShapeDB family and row | Contech structure | Published crown / shoulder radius (ft) | Fitted crown / shoulder radius (ft) | Published approximate area (ft²) | Fitted area (ft²) | ShapeDB area (ft²) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| High-Profile 0 | 69A15-9 | 13.083 / 4.500 | 13.113 / 4.514 | 152 | 152.285 | 152 |
| Low-Profile 9 | 93A24 | 17.667 / 6.333 | 17.675 / 6.319 | 217 | 217.290 | 217 |
| Low-Profile 21 | 117A33 | 22.250 / 8.167 | 22.244 / 8.132 | 367 | 367.330 | 377 |

The steel 117A33 matches ShapeDB row 21's nominal maximum and bottom widths
and total rise. The aluminum guide gives 368 ft² for the corresponding
39A11 with the same published radii and slightly different dimensions.

## Reconstruction and screening

The fitted section is symmetric about the sampled crown. With
`H` the crown height, `Rt` the crown radius, `Rc` the shoulder radius and
`n = (sin 40°, cos 40°)`, the crown centre is `T = (0, H - Rt)`
and the shoulder centre is `C = T + (Rt - Rc)n`. The two circles meet
at `T + Rt n` with a common tangent. The maximum half-span is
`C.x + Rc`. In the High-Profile section, the lower circle has radius
`Rt` and centre `(C.x + Rc - Rt, C.y)`. In the Low-Profile section,
the shoulder circle continues to the bed. Each bottom half-span is
the positive x-coordinate where the applicable side arc meets `y = 0`.

The fit estimates the two radii from signed radial distances to the upper
samples on both sides and, for High-Profile Arch, to the positive lower
samples. The manufacturer specifies the arc transitions. The reported
sample distances use the bounded arcs and horizontal bed segment. The
full geometric area is twice the signed integral of `y dx` along
the right-half arc chain from crown to bed edge. For centre height `cy`,
radius `R` and decreasing polar angle `a` to `b`, an arc contributes
`cy R (cos b - cos a) + R² ((a - b)/2 - (sin(2a) - sin(2b))/4)`.
The lower side can move inward as it descends, so its contribution
uses the signed horizontal increment. Neither fit uses catalogue area
or dimensions as inputs. The experiment emits an eligible area when
both envelopes are within 6.1 mm of the section and maximum span,
bottom span and rise are each within one inch of the nominal values.
These are experimental reconciliation thresholds. The exported coordinates
are rounded to 0.01 ft and the catalogue dimensions are mostly quoted to
the nearest inch.

| Family | Rows | Upper distance, worst per row (mm) | Lower distance, worst per row (mm) | Area residual range | Experimental areas emitted |
| --- | ---: | ---: | ---: | ---: | ---: |
| High-Profile | 72 | 0.64 to 3.33 | 0.76 to 3.50 | −0.497% to +0.383% | 70 |
| Low-Profile | 52 | 1.09 to 3.28 | 76.2 to 207.5 | −2.565% to +1.109% | 0 |

High-Profile row 18 in both materials has a fitted bottom span
41.0 mm below nominal, despite fitting both sampled envelopes. Analytical
area is withheld for these rows. Low-Profile ordinates below the end
stations reproduce a reflection of each upper ordinate about the sampled
end elevation, clipped at zero, to within one coordinate increment
(0.01 ft, approximately 3.05 mm). Those sampled end elevations are above
the fitted side circle centres. The reflection therefore provides
a description of the tabulated geometry, while the manufacturer's
tangent side returns to the bed below the true maximum-width station.
Selection of the lower section for a hydraulic model requires evidence
from native runs or a design-specific section survey.

## Omitted maximum-width stations

The outer samples on Low-Profile rows 9, 21, 23 and 25 sit
above the true side extremum predicted by the upper tangent circles.
The results repeat in both materials. The analytical maximum width
recovers the nominal value within 3.7 mm in each case. The area columns
quantify the portion of the fitted shape beyond both sampled end
stations, assuming symmetric truncation. A calculation on the same
continuous model isolates this effect from linear interpolation and
alternative lower envelopes.

| Low-Profile row | Fitted width less sampled width (mm) | Fitted width less nominal width (mm) | Fitted area beyond sampled end stations (m²) | Fitted area residual |
| --- | ---: | ---: | ---: | ---: |
| 9 | +39.0 | −3.7 | 0.0142 | +0.134% |
| 21 | +50.7 | −3.1 | 0.0239 | −2.565% |
| 23 | +72.7 | +0.6 | 0.0477 | +0.431% |
| 25 | +72.2 | +0.04 | 0.0471 | +0.057% |

On row 21 the side strips add approximately 0.07% of fitted area. The
analytical model and independent manufacturer area both point to about
367–368 ft² while ShapeDB reports 377 ft². Omission of the side strips
accounts for only a small fraction of that difference. Sixteen
Low-Profile rows across both materials exceed a 0.5% area difference
with the analytical model.

From the repository root, with `run-hy8` installed in editable mode,
run the row-by-row comparison and focused tests.

```text
python scripts/arch_circles.py
python -m pytest tests/test_arch_circles.py
```

[contech-low]: https://www.conteches.com/media/jf4md1sn/super-span_design-guide.pdf#page=7
[contech-high]: https://www.conteches.com/media/jf4md1sn/super-span_design-guide.pdf#page=9
[contech-aluminum]: https://www.conteches.com/media/jf4md1sn/super-span_design-guide.pdf#page=15
