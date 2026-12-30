# API Reference

The sections below expose the maintained public modules and supporting types for
the `run_hy8` package.

## Models

::: run_hy8.models
    options:
      filters:
        - "!^_[^_]"
        - "!^(hw_from_q|q_from_hw|q_for_hwd)$"

## Hydraulic helpers

::: run_hy8.hydraulics
    options:
      filters:
        - "!^_[^_]"
        - "!^HydraulicsResult$"

::: run_hy8.hydraulics.HydraulicsResult
    options:
      docstring_style: numpy
      heading_level: 3

### CulvertCrossing headwater methods

::: run_hy8.models.CulvertCrossing.hw_from_q
    options:
      docstring_style: numpy
      heading_level: 4

::: run_hy8.models.CulvertCrossing.q_from_hw
    options:
      docstring_style: numpy
      heading_level: 4

::: run_hy8.models.CulvertCrossing.q_for_hwd
    options:
      docstring_style: numpy
      heading_level: 4

### Hy8Project headwater methods

::: run_hy8.models.Hy8Project.hw_from_q
    options:
      docstring_style: numpy
      heading_level: 4

::: run_hy8.models.Hy8Project.q_from_hw
    options:
      docstring_style: numpy
      heading_level: 4

::: run_hy8.models.Hy8Project.q_for_hwd
    options:
      docstring_style: numpy
      heading_level: 4

## Roadway overtopping

::: run_hy8.overtopping

## Results

Use `parse_rst_with_units(path)` and `parse_rsql_with_units(path)` to retain
source-unit evidence without adding fields to the existing data dictionaries
or rows. Both return a `ParsedReport` containing the source path, source
format, supported format contract (HY-8 v8), the original parser's data
structure, and a tuple of immutable `ReportUnitEvidence` records.

For example:

```python
from pathlib import Path

from run_hy8 import Hy8Results, parse_rst_with_units

report = parse_rst_with_units(Path("crossing.rst"))
crossing_name = next(iter(report.data))
rows = Hy8Results(report.data[crossing_name]).rows
for item in report.unit_evidence:
    print(item.crossing, item.field, item.declared_unit, item.effective_unit, item.basis)
```

- RST evidence is retained once per crossing, report table, culvert index
  (if applicable), and numeric field. It includes the original label, exact
  declared token (e.g. `cfs`), canonical source unit (e.g. `ft3/s`), effective
  output unit (`m3/s`), and applied conversion factor. For repeated fields,
  evidence corresponds to the last occurrence, matching the parser's retained
  data. The crossing velocity alias and flow matching tolerance inherit their
  source evidence; no additional records are emitted for them.
- A recognized unlabelled legacy RST field is marked `legacy_unlabelled` with
  `source_unit=None` and `declared_unit=None`. A factor of one and the expected
  effective output unit describe the retained legacy parser behaviour, not
  independently verified source units. Explicit incompatible declarations
  still raise an error. Unrecognized and omitted fields have no evidence.
- RSQL evidence is marked `format_contract`: supported v8 files store
  `FlowProfileFlow` in `ft3/s` and `HeadwaterToDepth` as a dimensionless ratio.
  These are not observed declaration tokens. Evidence is stored once for each
  supported field present in at least one completed profile per crossing,
  not for each profile. It is not proof that every profile contains that field
  or a finite value. Other raw fields and legacy `headwater_depth` remain
  unqualified. The format contract is not an observed executable version.

The legacy functions `parse_rst` and `parse_rsql` retain their original
return structures and do not collect evidence. No new unit conversion or
`DataFrame` schema changes are required by downstream consumers.

::: run_hy8.results
    options:
      filters:
        - "!^_[^_]"
        - "!^parse_(rst|rsql)(_with_units)?$"

::: run_hy8.results.parse_rst
    options:
      docstring_style: numpy
      heading_level: 3

::: run_hy8.results.parse_rst_with_units
    options:
      docstring_style: numpy
      heading_level: 3

::: run_hy8.results.parse_rsql
    options:
      docstring_style: numpy
      heading_level: 3

::: run_hy8.results.parse_rsql_with_units
    options:
      docstring_style: numpy
      heading_level: 3

## HY-8 executable

::: run_hy8.executor

## Reader

::: run_hy8.reader
    options:
      filters:
        - "!^_[^_]"
        - "!^(load_project_from_hy8|culvert_dataframe)$"

::: run_hy8.reader.load_project_from_hy8
    options:
      docstring_style: numpy
      heading_level: 3

::: run_hy8.reader.culvert_dataframe
    options:
      docstring_style: numpy
      heading_level: 3

## Writer

::: run_hy8.writer

## Configuration

::: run_hy8.config

## Inlet configurations

::: run_hy8.inlet_configurations

## Elliptical culvert catalogue

::: run_hy8.ellipse_catalogue

## Material codes

::: run_hy8.material_codes

## Type helpers

::: run_hy8.type_helpers

## Unit conversions

::: run_hy8.units

## Field unit metadata

::: run_hy8.unit_contracts
