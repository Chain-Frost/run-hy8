# HY-8 ShapeDB arch and metal box geometry audit

See the [row register](arch_register.md) for the interpolation and dimensional investigations.

The HY-8 8.0.1.2 ShapeDB contains sampled geometry for 1,014 catalogue rows
across six candidate families. The lossless
[ShapeDB export](https://github.com/Chain-Frost/run-hy8/tree/main/reference_docs/catalogue) identifies the
database by SHA-256
`2479e9444feaff529313e18a1b26fc2de4f6b6c541db58477da6bebc602164a7`.
The geometry extraction runs from the pinned JSON in a source checkout.

## Coordinates, units and interpolation

Each `Geometry/Data` array has axes `[19, 3, catalogue row count]`.
Catalogue alignment, profile symmetry and dimensional reconciliation support
interpreting the three columns as horizontal station, upper elevation above
invert and lower elevation above invert. All three sampled coordinates are in
feet, including Pipe Arch, whose named span, rise and radii are in inches.

The other five families store named dimensions in feet and may also carry a
separate inch component in `Span 2`, `Rise 2`, `Max Span 2`, or
`Bottom Span 2`. These datasets are present in the raw nodes and absent from
the named parameter CSV. The conversion adds the inch component to the feet
value before converting to SI. Areas are in square feet across all families.
For example, generic Corrugated Aluminum row 0 has a source span of 6 ft, a
rise of 1 ft + 9.5 in and a sampled crown of 1.79 ft. In the first Concrete
Pipe Arch row, the profile reaches a span of 1.50 ft and a rise of 0.91667 ft,
consistent with that row's 18 in span and 11 in rise.

The interpreter preserves source order, including the first zero-valued
origin when present. It discards only trailing all-zero padding and retains
unequal upper and lower sidepoints, repeated stations and decreasing stations
as evidence. The area estimate integrates the difference between the two
envelopes with straight segments between adjacent points. A repeated station
contributes zero strip area and fails the single-valued station screen. A
decreasing station or crossed envelope prevents a linear area estimate.
Straight segments are a reproducible screening choice. The interpolation
implemented by HY-8 and the wetted-perimeter treatment of open bottoms require
native evidence. High- and Low-Profile Arch carry positive lower ordinates
near their sidepoints even where the central lower ordinate is zero. A lower
envelope alone cannot establish the extent or roughness of the hydraulic bed.

## All-family screening

The thresholds below are independent diagnostics. A reported dimension or
area differs when its absolute fractional difference from its combined
nominal value exceeds 0.5%. Area is sensitive to sparse sampling and
interpolation. Counts overlap, and unavailable area estimates are excluded
from the area column. The extraction retains discrepancies and source
identities for explicit model selection and review.

| Family | Rows | Station or envelope defects | Span differences | Rise differences | Linear area differences | Linear area residual range |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Arch, Open Bottom | 122 | 2 | 0 | 1 | 62 | −16.70% to +1.89% |
| Concrete Open-Bottom Arch | 319 | 0 | 0 | 0 | 69 | −6.93% to 0.00% |
| High-Profile Arch | 72 | 0 | 0 | 0 | 60 | −1.23% to −0.31% |
| Low-Profile Arch | 52 | 0 | 8 | 0 | 48 | −3.84% to −0.23% |
| Metal Box | 223 | 8 | 138 | 147 | 152 | −2.50% to +2.05% |
| Pipe Arch | 226 | 2 | 1 | 0 | 97 | −12.24% to +27.28% |

- Generic Corrugated Aluminum rows 39 and 42 have entirely zero geometry.
  Corrugated Steel row 39 has a sampled rise of 7.6667 ft against the nominal
  8 ft + 11 in.
- The two High-Profile tables share identical sampled profiles row for row.
  The two Low-Profile tables do likewise. Low-Profile rows 9, 21, 23 and 25
  in both materials have sampled widths 0.51–0.62% below nominal Max Span.
- Eight Metal Box rows contain repeated horizontal stations. The Corrugated
  Steel width differs on all 136 rows, and its rise differs on 126.
  For example, steel row 0 has a 9 ft + 8 in nominal span and sampled width
  of 9.84 ft, with a nominal rise of 2 ft + 7 in and sampled rise of 2.65 ft.
  The evidence does not resolve the source of these differences.
- Pipe Arch has one profile with backtracking stations and one with a repeated
  station. Both are among the tangent exceptions below.

## Pipe Arch tangent exceptions

The audit calls the independent
[`PipeArchGeometry`](https://github.com/Chain-Frost/ryan-culverts/blob/b900af8144ae337465111b8336b87b445058ace5/src/culvert_solver/geometry/pipe_arch.py)
from `ryan-culverts` commit `b900af8144ae337465111b8336b87b445058ace5`.
It passes native rise, Br, Tr and Cr in metres and compares tangent span
and full area with the catalogue. The tangent method determines the corner
centre by internal tangency. The experiment separately evaluates the three
nominal circles with bottom and top centres on the profile axis, and the
corner centre offset by `Span/2 - Cr` horizontally and located at height
`B`. It records the signed distance error from each internal-tangency
condition and each profile's maximum distance to the nearest nominal circle.
A nearest-circle match does not prescribe arc boundaries or prove a
continuous profile.

| Material | Rows | Both within 0.5% | Span only differs | Area only differs | Both differ | Outside tangent domain |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Aluminum Structural Plate | 92 | 71 | 2 | 10 | 9 | 0 |
| Concrete | 17 | 17 | 0 | 0 | 0 | 0 |
| Steel Structural Plate | 66 | 63 | 1 | 2 | 0 | 0 |
| Steel or Aluminum | 51 | 22 | 4 | 2 | 21 | 2 |
| Total | 226 | 173 | 7 | 14 | 30 | 2 |

The sidepoint ordinates agree with B within 1 µm in 225 rows. Among the 53
exceptions, 48 sets of sampled points lie within 0.1 mm of their nearest
nominal circles. All 53 have nominal top-to-corner tangency discrepancies
greater than 0.1 mm under the source Span and B interpretation. The two
outside the solver's domain are Steel or Aluminum Category 1/Sub Category 1
rows 0 and 2. Both imply tangent corner centres outside the required interval
between the axial centres.

Specific rows show why span agreement and sample-circle fit are insufficient.

- Steel Structural Plate Category 1/Sub Category 1 row 17 has a tangent span
  residual of −0.037% with area residual −11.83%. Its sampled linear area
  is also −12.24% relative to the catalogue, so the nominal area remains
  unexplained.
- Aluminum Structural Plate Category 2/Sub Category 1 row 0 has the largest
  tangent area excess at +17.09%. Its sampled linear area is +27.28%.
- Steel Structural Plate Category 2/Sub Category 1 row 22 repeats an x
  station, departs from the nearest nominal circle by up to 80.3 mm and
  has a tangent span discrepancy of +8.94%.
- Steel or Aluminum Category 1/Sub Category 1 row 1 extends about 2.2 mm
  past each nominal endpoint and reverses station order near the ends.
  Category 1/Sub Category 3 row 7 has a sidepoint ordinate 36.9 mm above B
  and also departs from the nominal-circle loci.
- The sampled linear area lies within 0.5% of the catalogue on only five
  tangent exceptions. Substituting sampled linear geometry wholesale would
  leave significant discrepancies.

## Reproduction

From the repository root, with `run-hy8` installed in editable mode, run:

```text
python scripts/audit_shapedb_profiles.py --output <output-directory> --ryan-culverts <sibling-checkout>
```

The script writes `profiles.csv` with SI coordinates, exact table and dataset
paths, zero-based row identities and all screening metrics. With the local
solver checkout it also writes `pipe_arch_tangent.csv` for every Pipe Arch
row and `pipe_arch_exceptions.csv` for the 53 exceptions. Each tangent row
records the solver commit. Omit `--ryan-culverts` for the profile-only output.
No HY-8 executable or HDF5 dependency is required. The audit establishes
offline geometry evidence. Native selector and report reconciliation require
HY-8 runs.

## Independent section check

Install the draft [Ryan Culverts solver](https://github.com/Chain-Frost/ryan-culverts/pull/86)
and this checkout in the same development environment. Run
`python scripts/check_arch_sections.py`. Neither package requires the other
for normal use.

For each supported non-pipe section the check clips vertical strips at
10%, 25%, 50%, 75%, 90% and 100% of sampled rise. The integral of water
height gives area. Integrating half the squared water height gives the
pressure moment. Subtract the roof contribution from the floor contribution
in each calculation. This provides a separate check of the solver's
horizontal layers. At the three shallowest levels the script also recovers
depth from critical and uniform discharge to within one micrometre.

The calculation covers 120 corrugated open-bottom arches, 319 concrete
open-bottom arches, 72 high-profile arches, 52 low-profile arches and 214
metal boxes. Ten rows fail the source screen. Aluminum metal box row 83
has an internal horizontal ledge outside the solver's single-width model.
Of the 777 sections checked, 398 have at least one nominal discrepancy.
The checks establish consistency for the same sampled polygon only.
For a specific design, establish the actual bed, profile, roughness and
entrance independently. Follow the [native comparison procedure](work/native-arch-comparison.md)
before accepting numerical agreement with HY-8.
