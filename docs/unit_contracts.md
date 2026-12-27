# Unit contracts and metadata

Use SI for new project inputs whenever possible. The existing authoring API
also accepts English geometry and flows. These are **three distinct unit
contracts**, not interchangeable display settings:

| Boundary | Length/elevation | Discharge |
| --- | --- | --- |
| Python project with `UnitSystem.SI` or JSON with `project.units: "SI"` | m | m3/s |
| Python project with `UnitSystem.ENGLISH` or JSON with `project.units: "EN"` | ft | ft3/s |
| HY-8 v8 project-file storage (`.hy8`), either display flag | ft | ft3/s |
| Imported project returned by `load_project_from_hy8` | m | m3/s |
| Parsed and computed hydraulic results | m | m3/s |

Changing an authored project's `units` **without converting its geometry and
flows** changes the physical inputs written by the adapter. The authoring
setting currently also selects the file's `UNITS` display flag. In the
already-written HY-8 file, that flag selects display units, not storage units.
The reader normalizes both display variants to an SI project; it does not
retain the original display flag as a model input declaration. Independent
SI authoring and display selection would require an explicit new API, not
a reinterpretation of existing English projects.

## Field metadata

`field_units(model_type, *, project_units=None)` returns a shared read-only
mapping of physical field names to unit labels. It does not convert or wrap
values and does not add properties to serialized dictionaries, results or
DataFrames.

```python
from run_hy8 import CulvertBarrel, Hy8ResultRow, UnitSystem, field_units

assert field_units(CulvertBarrel, project_units=UnitSystem.SI)["span"] == "m"
assert field_units(CulvertBarrel, project_units=UnitSystem.ENGLISH)["span"] == "ft"
assert field_units(Hy8ResultRow)["flow"] == "m3/s"
```

Use the enclosing project's unit system for `CulvertBarrel`,
`FlowDefinition`, `RoadwayProfile`, `TailwaterDefinition`, and
`HydraulicsResult` (requests use project units; computed fields use SI).
For a crossing executed separately, pass its explicit unit system.
`Hy8ResultRow`, `Hy8CulvertResult`, `Hy8Series`, `Hy8CulvertSeries` and
`FlowProfile` have fixed units. `EllipticalCatalogueSize` exposes mixed
source fields (inches and square feet) alongside their converted
properties (metres and square metres).

The mapping contains exact field or physical-property names. For homogeneous
lists or tuples, the label applies to each element. A missing key means no
unit is identified by this metadata; it is not assumed to be dimensionless.
A type with no metadata raises `KeyError`; a contextual type requires an
explicit `UnitSystem`.

Same-dimensional fields must still have the correct engineering meaning:

- Span, rise, station, depth and elevation are not interchangeable; elevations
  use a consistent project datum. Depth is a relative vertical distance.
- Channel gradient is a rise/run ratio; side slope describes horizontal
  distance per vertical rise. Neither is a percentage.
- Discharge is volume per time; velocity is length per time, not discharge.
- The headwater-to-depth ratio (HW/D) is dimensionless. The legacy
  `headwater_depth` field in the parsed profile/merged result is not derived
  from HW/D and remains unavailable (`NaN`) when reading the report.
- Manning roughness uses the conventional SI coefficient
  `s/m^(1/3)`; HY-8 keeps its numerical Manning value unchanged between
  both project systems, including catalogue defaults. It is not a length
  or a dimensionless ratio.
- The user-defined roadway coefficient for `Q = C L H**1.5` is always
  authored in `m^(1/2)/s`, even for an English-authored project.
  `WEIRCOEFF` stores `ft^(1/2)/s`; use the existing explicit conversion in
  [roadway overtopping](roadway_overtopping.md), not a length conversion.

Identifiers and counts are omitted. Unsupported nonconstant tailwater
models and rating-curve tuples are not qualified by these declarations.
The existing constant-tailwater model has unused channel geometry fields;
their metadata is not an assertion that advanced tailwater is supported.

## Result source evidence

The supported numeric RST fields are normalized from their report labels:
`cms` or `cfs` for discharge, `m` or `ft` for elevation, depth and length,
and `m/s` or `ft/s` for velocity. Known report fields with explicit
incompatible or unsupported declarations raise `ValueError` before
numeric parsing; e.g. `Total Discharge (ft)` or `Outlet Velocity (L/s)`.
Existing previously recognized unlabelled legacy fields retain their
factor-of-one behaviour and must be treated as unknown actual source units,
not evidence that the source used SI. Unrecognized report fields continue
to be ignored.

The RST file itself retains the original labels; the returned series contain
the normalized values, not a map of observed declarations. Retain the raw
file for source audit. The reported half-increment flow matching tolerance
is normalized to SI. The RSQL adapter uses the established v8 English
`FlowProfileFlow` storage contract independent of RST display units;
`headwater_to_depth_ratio` is dimensionless. Original strings stay in
`FlowProfile.raw_fields` and in merged `profile_fields` where a profile
is matched.

For a spreadsheet batch comparison, the existing fixed source schema expects
SI: `Q` in m3/s; `V` in m/s; `US_h`, `DS_h`, `Length`, `US Invert`,
`DS Invert`, `Height` in m; `n or Cd` means Manning roughness for this
workflow; `number_interp` is a positive integral barrel count. The batch
does not infer units from values or support per-column unit declarations.
`culvert_dataframe(project)` exposes the authored fields as-is, so use
`field_units(CulvertBarrel, project_units=project.units)` for their units.

## Boundaries of this increment

This metadata describes expected contracts, not actual declaration evidence
or conversion of arbitrary user-provided units. Automatic input conversion
from arbitrary quantities, independent display selection for an SI model,
and machine-readable capture of original RST declarations (including
unknowns) remain potential additive API increments tracked by
[issue #27](https://github.com/Chain-Frost/run-hy8/issues/27). No generic
units dependency or solver/file conversion constants have been changed.
The legacy comparison script and Windows executable qualification remain
separate work.
