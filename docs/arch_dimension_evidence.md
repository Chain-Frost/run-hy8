# Arch and metal box dimension evidence

This review covers ARC-10, ARC-13 and ARC-14 using the retained HY-8
8.0.1.2 ShapeDB export. Row numbers are zero-based within each table.
Nominal dimensions combine the feet and companion inch fields. Area
departures below are the trapezoidal integral between the sampled envelopes
minus the nominal area. The 0.5% screen reports differences in the data.
The [ShapeDB geometry audit](shapedb_geometry_audit.md) identifies the pinned
source. The catalogue extraction manifest is in the repository at
`reference_docs/catalogue/manifest.json`. The numerical comparisons can be reproduced
from the source checkout with an editable installation.

```console
python scripts/check_arch_dimensions.py
```

## Concrete open-bottom arch, categories 11–13 (ARC-10)

All 69 rows have the expected sampled span and rise. Each of the three
23-row tables has an essentially constant area deficit across rises from
9 ft 6 in to 15 ft. Categories 1–10 agree with their nominal areas to
within the 0.5% screen.

| Category | Nominal span (ft) | Width weighted by positive roof ordinates (ft) | Sampled minus nominal area (ft²) | Largest residual after diagnostic lift (ft²) |
| --- | ---: | ---: | ---: | ---: |
| 11 | 48 | 47.990 | −23.995 | 0.000045 |
| 12 | 54 | 53.170 | −26.585 | 0.000036 |
| 13 | 60 | 59.160 | −29.580 | 0.000054 |

For each segment, multiply its horizontal width by the fraction of its two
end ordinates that are positive, and sum. Lifting those positive roof
ordinates by 0.5 ft adds exactly half that weighted width to the
trapezoidal area in square feet. The zero end ordinates stay fixed, as do
the two near-end zero ordinates in categories 12 and 13. The weighted
width also matches the nominal area change per foot of rise. This
identifies a consistent six-inch difference in the representation of area.
Applying the lift to the roof as a geometry correction would also
increase the crown height six inches above the independently matching
nominal rise.

The FHWA HY-8 v7.5 manual describes CON/SPAN geometry at three-inch rise
increments. The Kentucky Transportation Cabinet separately tabulates
manufacturer flow area and HY-8 v7.3 predefined area. At 12 ft rise, the
v7.3 column gives 500, 540 and 575 ft² respectively for the three spans,
matching the v8.0.1.2 nominal areas to the nearest square foot. At those
same rows the sampled v8.0.1.2 areas are 475.798, 513.310 and 545.358 ft².
Contech's standard CON/SPAN waterway chart lists 483, 543 and 578 ft².
The published data establish differences among the area sources and the
historical continuity of the nominal HY-8 area. The intended HY-8 ordinate
and invert datums remain unverified. [HY-8 v7.5 manual, p. 29, Concrete
Open Bottom Arch](https://wmsdocs.aquaveo.com/HY-8_UserManual_v7.5.pdf#page=29).
[KYTC Approved Three-Sided Culverts, p. 53, table and notes
2–4](https://transportation.ky.gov/Highway-Design/Drainage%20Manual/KYTC_Approved_Culverts.pdf#page=53).
[Contech Precast Waterway Charts, p. 1, standard CON/SPAN bridge
units](https://www.conteches.com/media/2oxousw4/precast-waterway-charts.pdf#page=1).

The six-inch lift is an area diagnostic. Select a geometry for hydraulic
comparison only after verifying the applicable section drawing or native
calculation evidence, including the measurement datums and floor
treatment.

## Metal boxes (ARC-13)

The historical AISI steel box layout reproduced by FHWA identifies the
bottom opening width as span and the baseline-to-crown height as rise.
The FHWA table matches ShapeDB nominal examples, including steel rows 0
and 1 at 9 ft 8 in × 2 ft 7 in (20.8 ft²) and 10 ft 1 in × 3 ft 4 in
(28.4 ft²). Contech Table 49C explicitly provides inside dimensions and
inside flow area for the aluminum boxes, with examples matching ShapeDB
rows 0, 32, 72 and 83 as Contech box numbers 1, 33, 73 and 84.
The Contech shell section distinguishes inside crest and outside valley.
[FHWA Culvert Inspection Manual, Appendix B, printed p. 172 / PDF p. 184,
Corrugated Steel Box Culverts](https://rosap.ntl.bts.gov/view/dot/54354/dot_54354_DS1.pdf#page=184).
[Contech Aluminum Box Culvert Design Guide, printed pp. 65, 70–71, shell
section and Table 49C](https://www.conteches.com/media/fxxafwas/alum-box-culvert_design-guide.pdf#page=7).

| Material | Profiles in range summary | Span difference (in) | Rise difference (in) | Area difference (ft²) | Area difference (%) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Corrugated Steel | 129 / 136 | +1.400 to +2.600 | +0.200 to +1.480 | +0.334 to +1.808 | +0.834 to +2.046 |
| Corrugated Aluminum | 85 / 87 | −1.020 to +0.606 | −0.452 to +3.850 | −1.259 to +0.323 | −0.696 to +0.172 |

For steel, measuring about half the two-inch corrugation depth beyond
each inside crest would increase the span by about 2 in and the rise
by about 1 in for an open-bottom box. This is compatible with the
direction and scale of the steel data. The published nominal table
and the sampled ShapeDB coordinates give insufficient evidence for
a reference-surface conversion or a uniform correction. The legacy ASTM
A964 specification §5.1.4 and Note 1 address nominal dimensions and
unobstructed area separately because internal stiffeners can reduce
available area. [NCSPA Corrugated Steel Pipe Design Manual, Chapter 2,
steel box sections](https://truenorthsteel.com/wp-content/uploads/2020/06/NCSPA_Design_Manual_Chap2.pdf#page=68).
[ASTM A964/A964M-03 (2011), p. 4, §5.1.4 and Note
1](https://www.corrugatedmetalculvert.com/pdf/ASTM_A964-A964M-03%282011%29.pdf#page=4).

The aluminum data show no comparable family-wide positive span and rise
shift. Several records warrant individual review.

- Steel rows 96, 104, 112, 120, 128, 129 and 130 and aluminum row 32
  contain repeated x stations. Their shape interpretation needs separate
  evidence before use.
- Aluminum row 83 has a nominal span of 303 in. Its otherwise symmetric
  samples would imply a span of about 303.126 in about the recorded crown,
  and the recorded final point is at x = 300.234 in and y = 37.145 in. The preceding
  point is at x = 300.126 in and the same height. The nominal manufacturer
  match corroborates the dimensions, while the geometry remains unresolved.
- Aluminum row 72 has a crown at 114.850 in against a 111 in nominal rise.
  Contech box 73 also lists 111 in. Its area difference is only +0.323 ft².
  Aluminum row 66 has an asymmetric sampled profile and an opening span
  1.020 in below the nominal 276 in. [Contech Table
  49C](https://www.conteches.com/media/fxxafwas/alum-box-culvert_design-guide.pdf#page=7).

## Corrugated open-bottom arches (ARC-14)

The FHWA Culvert Inspection Manual reproduces the original AISI
representative steel arch sizes. The drawing locates span at the arch
feet and rise from that baseline to the crown. The table footnote
specifies inside crests for dimensions of the 6 × 2 in bolted
corrugations. Its nominal figures include coarse whole- and half-square-foot
areas. Contech's later single-radius steel arch Table 22 gives areas to a
tenth of a square foot and sometimes uses different sizes, so it is a
separate catalogue. [FHWA Culvert Inspection Manual, Appendix B, printed
pp. 170–171 / PDF pp. 182–183, Representative Sizes of Structural Plate
Steel Arches](https://rosap.ntl.bts.gov/view/dot/54354/dot_54354_DS1.pdf#page=182).
[Contech Steel and Aluminum Structural Plate Design Guide, 9th ed., Table
22](https://www.conteches.com/media/400ocvgj/spdg-9th-edition.pdf#page=37).

ShapeDB's steel and aluminum tables have the same nominal data and share
59 exactly matching sets of decoded upper and lower coordinates.
Those 59 rows have matching spans and rises within 0.061 in. Nominal area
precision and interpolation between samples both affect the area
comparison. For instance, the 6 ft × 1 ft 9½ in row has a 7.5 ft² nominal
area and a 7.642 ft² polygon, yielding a 1.891% difference from just
0.142 ft². Across the 59 common profiles the area difference ranges from
−2.831 to +0.582 ft² (−2.588% to +1.891%). Thirty exceed the 0.5% area
screen. These differences alone cannot establish a corrected curve or
justify a blanket rounding allowance.

| Zero-based row | AISI and ShapeDB nominal span × rise, area | Steel sampled rise | Steel sampled area | Aluminum |
| --- | --- | ---: | ---: | --- |
| 39 | 18 ft × 8 ft 11 in, 126 ft² | 92.0 in (−15.0 in) | 104.959 ft² (−16.699%) | Missing coordinates |
| 42 | 19 ft × 9 ft 5½ in, 140 ft² | 113.0 in (−0.5 in) | 134.502 ft² (−3.927%) | Missing coordinates |

Each of these steel rows has the same x stations as the preceding steel
row in its own span group and has different ordinates. The steel profiles
and the aluminum absences should be retained as evidence. The AISI
nominal dimensions and areas identify the intended sizes. The geometry HY-8
uses in its hydraulic calculations remains unverified.

## Scope of verification

The literature comparisons establish nominal sources, explicitly defined
measurement conventions where stated, and hypotheses that explain some of
the numerical differences. The [native comparison plan](work/native-arch-comparison.md)
covers the remaining check against GUI-saved projects and independent
hydraulic results. The FHWA archive identifies HY-8 8.0.1.2 as the pinned
software release and supplies the corresponding manual with the installation.
[FHWA HY-8 8.0.1.2 archive](https://rosap.ntl.bts.gov/view/dot/88717).
