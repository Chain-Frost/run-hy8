# run-hy8

Build and inspect HY-8 projects, run the Windows HY-8 executable and read its results
from Python. Windows with Python 3.11–3.15 is supported.

## Choose a workflow

- To try the file writer in a writable directory, run the commands below. The demo
  writes a project without launching HY-8. Choose an unused output name.
- For a simulation, install HY-8 separately and configure its executable. Review the
  project units, geometry, flow range, tailwater and road levels before running.
- For independent SI calculations without HY-8, use
  [Ryan Culverts](https://github.com/Chain-Frost/ryan-culverts).
  [Ryan Crossings](https://github.com/Chain-Frost/ryan-crossings) covers alternatives,
  floodways and solver adapters. [Ryan Tools](https://github.com/Chain-Frost/ryan-tools)
  provides the broader project workflows.

```powershell
python -m pip install run-hy8
python -m run_hy8 --help
python -m run_hy8 demo --output demo.hy8
```

## Highlights

- Strongly typed dataclasses that describe flows, tailwater, roadway geometry, and culvert barrels.
- Separation between domain objects (`run_hy8.models`), on-disk serialization (`run_hy8.writer`), and process
  orchestration (`run_hy8.executor`).
- Friendly validation helpers that raise actionable errors before the HY-8 binary is invoked. At the moment this
  library intentionally supports a *subset* of HY-8 features (constant tailwater elevation, paved/gravel/user
  roadway surfaces, and circular, box, and catalogue-based elliptical culverts). When a configuration requires more advanced HY-8 options we surface a
  clear error that instructs the caller to finish the edit in the HY-8 GUI.
- Small CLI scaffold (`python -m run_hy8`) that can emit a demo file or build projects from
  JSON configs, and a `validate-only` mode to lint configs without writing any files.

## Project Structure

The `run-hy8` project is organized into the following modules:

- **`run_hy8.models`**: Contains the core data classes that represent the HY-8 project structure, including `Hy8Project`, `CulvertCrossing`, `CulvertBarrel`, `FlowDefinition`, `TailwaterDefinition`, and `RoadwayProfile`.
- **`run_hy8.reader`**: Handles the parsing of existing HY-8 project files (`.hy8`) into the object model.
- **`run_hy8.writer`**: Serializes the object model back into HY-8 project files.
- **`run_hy8.executor`**: Provides a wrapper around the HY-8 command-line executable for running simulations.
- **`run_hy8.hydraulics`**: Contains helper functions for running hydraulic scenarios and parsing the results.
- **`run_hy8.results`**: Parses the HY-8 output files (`.rst` and `.rsql`) into a more usable format.
- **`run_hy8.cli`**: Implements the command-line interface for the `run-hy8` package.
- **`run_hy8.config`**: Handles the loading of project configurations from JSON files.
- **`run_hy8.classes_references`**: Contains core data classes and references for `run-hy8`.
- **`run_hy8.type_helpers`**: Contains enums and enum helpers shared between HY-8 domain models.
- **`run_hy8.units`**: Contains unit conversion helpers shared across the `run-hy8` domain.

## Quick Start

After installation, build a single crossing in Python. For development from a source checkout,
install with `python -m pip install -e .` in a virtual environment.

```python
from pathlib import Path
from run_hy8 import (
    Hy8Project,
    CulvertCrossing,
    CulvertBarrel,
    FlowDefinition,
    FlowMethod,
    Hy8FileWriter,
    RoadwayProfile,
)

project = Hy8Project(title="Sample project", designer="River Engineer")
crossing = CulvertCrossing(name="Crossing 1")
crossing.flow = FlowDefinition(method=FlowMethod.MIN_DESIGN_MAX, minimum=1.0, design=1.5, maximum=2.0)
crossing.tailwater.constant_elevation = 99.1
crossing.tailwater.invert_elevation = 99.0
crossing.roadway = RoadwayProfile(width=10.0, stations=[-10.0, 10.0], elevations=[110.0, 110.0])
crossing.culverts.append(
    CulvertBarrel(
        name="Barrel 1",
        span=1.2,
        rise=1.2,
        inlet_invert_elevation=99.2,
        outlet_invert_station=20.0,
        outlet_invert_elevation=99.0,
    )
)
project.crossings.append(crossing)

writer = Hy8FileWriter(project)
hy8_file = writer.write(Path("output/sample.hy8"))
print(f"Wrote {hy8_file}")
```

`CulvertBarrel` defaults to a circular corrugated-steel pipe with a thin-edge-projecting inlet. For other
shape/material combinations, select a semantic HY-8 version 8 inlet configuration explicitly:

```python
from run_hy8 import ConcreteBoxInlet, CulvertBarrel, CulvertMaterial, CulvertShape

box = CulvertBarrel(
    name="Box 1",
    shape=CulvertShape.BOX,
    material=CulvertMaterial.CONCRETE,
    span=2.4,
    rise=1.2,
    inlet_configuration=ConcreteBoxInlet.SQUARE_EDGE_30_TO_75_DEG_WINGWALL,
)
```

Elliptical culverts use HY-8's version-pinned, material-specific size catalogues rather than
arbitrary mathematical ellipses. HY-8 8.0.1.2 provides 23 concrete sizes and 40
Steel-or-Aluminum sizes. A requested `span`/`rise` pair must match an entry for the selected
material; unsupported or reversed dimensions fail closed and are never replaced with a nearby size.

```python
from run_hy8 import (
    CulvertBarrel,
    CulvertMaterial,
    CulvertShape,
    EllipticalConcreteInlet,
    EllipticalSteelOrAluminumInlet,
    find_concrete_ellipse_catalogue_size,
    find_steel_or_aluminum_ellipse_catalogue_size,
)

concrete_size = find_concrete_ellipse_catalogue_size(1.524, 0.9652)
concrete_ellipse = CulvertBarrel(
    name="Concrete ellipse",
    shape=CulvertShape.ELLIPTICAL,
    material=CulvertMaterial.CONCRETE,
    span=concrete_size.span_m,
    rise=concrete_size.rise_m,
    outlet_invert_station=20.0,
    inlet_configuration=EllipticalConcreteInlet.SQUARE_EDGE_WITH_HEADWALL,
)

steel_size = find_steel_or_aluminum_ellipse_catalogue_size(
    241.0 * 0.0254,
    156.0 * 0.0254,
)
steel_ellipse = CulvertBarrel(
    name="Steel/aluminum ellipse",
    shape=CulvertShape.ELLIPTICAL,
    material=CulvertMaterial.STEEL_OR_ALUMINUM,
    span=steel_size.span_m,
    rise=steel_size.rise_m,
    outlet_invert_station=20.0,
    inlet_configuration=EllipticalSteelOrAluminumInlet.HEADWALL,
)
```

Catalogue selection supplies HY-8's required `BARRELGEOMETRY` parameters and the
size-specific Manning value. Steel-or-Aluminum catalogue roughness is not constant across all
40 sizes, so the selected catalogue row is authoritative when no explicit override is supplied.

Inlet configurations are separated by HY-8 shape and material:
`CircularConcreteInlet`, `CircularCorrugatedSteelInlet`, `CircularHdpeInlet`,
`ConcreteBoxInlet`, `EllipticalConcreteInlet`, and
`EllipticalSteelOrAluminumInlet`. The package supports HY-8 version 8 project files only.
The older context-free `InletEdgeType` and `InletEdgeType71` inputs are deprecated and emit a
`LegacyInletConfigurationWarning` when translated.

The empirical file-format findings and extension guidance are recorded in
[`docs/hy8_v8_inlet_configurations.md`](docs/hy8_v8_inlet_configurations.md).

Once an `.hy8` file exists you can run HY-8 with `run_hy8.executor.Hy8Executable`. Each high-level action returns
a `CompletedProcess` so scripting layers can inspect stdout/stderr or retry with different parameters.

### Offline Pipe Arch catalogue

The HY-8 8.0.1.2 Pipe Arch catalogue is available for offline size and
geometry lookup. It contains 226 source rows across concrete, steel or
aluminum, steel structural plate, and aluminum structural plate.

```python
from run_hy8 import PipeArchMaterial, find_pipe_arch_catalogue_sizes

matches = find_pipe_arch_catalogue_sizes(
    span_m=0.4572,
    rise_m=0.2794,
    material=PipeArchMaterial.CONCRETE,
)
for size in matches:
    print(size.area_m2, size.manning_n, size.table_path, size.row_index_zero_based)
```

The lookup returns every matching row, including distinct catalogue rows
with the same dimensions. A missing size returns an empty tuple. Span and
rise are orientation-sensitive and compared independently in metres with
a default absolute tolerance of 2 micrometres. Use
`pipe_arch_catalogue_for_material` to browse every row for one material.
Each row retains the original dimensions and geometry values, with SI
properties for length and area. The source and unit conventions are recorded
in [the catalogue evidence](reference_docs/catalogue/README.md#pipe-arch-catalogue).
Pipe Arch project reading, writing and execution require separate
project-card evidence and native validation.

### Offline arch and metal box catalogues

See the [geometry audit](docs/shapedb_geometry_audit.md) and [Windows comparison procedure](docs/work/native-arch-comparison.md) for the six families and their limitations.

The HY-8 8.0.1.2 tables for Arch (Open Bottom), Concrete Open-Bottom Arch, High-Profile Arch,
Low-Profile Arch, and Metal Box are available for offline size and area
lookup. Use `span_m` for open-bottom arches and metal boxes, or
`max_span_m` with an optional `bottom_span_m` for high- and low-profile arches.

```python
from run_hy8 import ArchBoxCatalogueMaterial, ArchBoxCatalogueShape, find_arch_box_catalogue_sizes

matches = find_arch_box_catalogue_sizes(
    shape=ArchBoxCatalogueShape.HIGH_PROFILE_ARCH,
    material=ArchBoxCatalogueMaterial.CORRUGATED_STEEL,
    max_span_m=6.9596,
    rise_m=4.445,
)
for size in matches:
    print(size.bottom_span_m, size.area_m2, size.table_path, size.row_index_zero_based)
```

Matching checks each supplied dimension independently within 2 micrometres
by default and returns all matching source rows. Browse every row for a
shape and material with `arch_box_catalogue_for`. Dimensions and areas retain
their native feet, secondary inches and square feet alongside SI properties. Concrete
open-bottom entries retain source notes and the stored span-to-rise value.
See [the catalogue evidence](reference_docs/catalogue/README.md#arch-and-metal-box-catalogues)
for table coverage and units. Project-file support and hydraulic validation
require separate native evidence.

## TUFLOW integration ownership

TUFLOW-specific culvert ingestion and batch evaluation live in
[ryan-tools](https://github.com/Chain-Frost/ryan-tools), not in this package.

The former `scripts/culvert_demo-from-tuflow.py` and
`scripts/culvert_demo-from-1d_nwk.py` workflows have been migrated downstream in
[ryan-tools PR #100](https://github.com/Chain-Frost/ryan-tools/pull/100), where they
support explicit `hy8` or `ryan-culverts` engine selection. `run-hy8` remains
responsible for generic HY-8 project construction, execution and result parsing.

## Reading existing HY-8 projects

Existing HY-8 files can be parsed back into the same object model via `run_hy8.reader.load_project_from_hy8`. The
[`scripts/gen-hy8-example.py`](scripts/gen-hy8-example.py) helper demonstrates the flow in a standalone script; inline
usage looks like:

```python
from pathlib import Path
from run_hy8 import Hy8FileWriter, load_project_from_hy8

source_path = Path("tests/example_crossings.hy8")
project = load_project_from_hy8(source_path)
project.title = "Round-tripped project"

round_tripped = Hy8FileWriter(project).write(Path("output/round_trip.hy8"))
print(f"Serialized {round_tripped}")
```

The reader converts project dimensions and flows to SI, regardless of the stored display flag. Use `preserve_display_units=True` to retain that flag as a separate project setting. Review the supported fields before
rewriting an existing file. The writer only serializes the features represented by the model.

## Parsing HY-8 outputs

When HY-8 finishes a run it emits `.rst` (culvert summary table) and `.rsql` (flow profile) files next to the project.
`run_hy8.results` contains parsers for both formats plus a `Hy8Results` helper that merges them into easier-to-query
rows:

```python
from pathlib import Path
from run_hy8 import Hy8Results, parse_rst, parse_rsql

crossing = "Crossing 1"
rst_data = parse_rst(Path("output/sample.rst"))
rsql_profiles = parse_rsql(Path("output/sample.rsql"))

series = rst_data[crossing]
profiles = rsql_profiles.get(crossing, [])
results = Hy8Results(series, profiles)
best_design = results.require_flow(1.5)
print(f"Design headwater: {best_design.headwater_elevation} m")
```

Each result row also retains diagnostics for every culvert in the crossing. The
culvert index is the zero-based value written by HY-8:

```python
for culvert in best_design.culverts:
    print(
        culvert.name,
        culvert.inlet_control_depth,
        culvert.outlet_control_depth,
        culvert.full_length,
        culvert.free_length,
    )
```

HY-8 occasionally appends `*` or `**` to a reported control depth. The numeric
portion remains available as a float and the marker is retained separately in
`inlet_control_depth_qualifier` or `outlet_control_depth_qualifier`. Parsed hydraulic
results use SI units (m, m³/s, m/s) even when HY-8 displays English units.
Profile fields in `raw_fields` retain the original strings. See the
[HY-8 control-depth qualifier legend](docs/headwater_helpers.md#hy-8-control-depth-qualifiers)
for the meaning and limitations of `*` and `**`.

Use `parse_rst_with_units` when an audit needs the declared unit, applied conversion
factor and effective SI unit for each retained report field. The
[wheel catalogue](src/run_hy8/capabilities.json) contains a runnable synthetic report
example. With Ryan Tools installed, open it using `ryan-tools guide hy8.read_rst_report`.

These utilities power `scripts/batch_hy8_compare.py` and let you automate regression checks without opening the HY-8 GUI.

## HY-8 executable location

The repository stores its default HY-8 path inside [`HY8_PATH.txt`](HY8_PATH.txt). Update that file if HY-8 is installed
somewhere else—the helpers automatically pick up the new value. `Hy8Executable()` falls back to the path recorded in the
file (or the `HY8_EXE` / `HY8_EXECUTABLE` environment variables) so scripts can simply do `Hy8Executable()` without
passing a path every time. Call `Hy8Executable.configure_default_path(Path(...))` to override the default for the
current process, or `Hy8Executable.persist_default_path(Path(...))` to update both the in-memory default and the
`HY8_PATH.txt` file. All command-line tooling also respects these settings; pass `--run-exe` to override on a
per-invocation basis if needed.

## Configuration via JSON

Intentional roadway studies can select `RoadwayOvertoppingPolicy.WARN` or `ALLOW`
in the hydraulic helpers, or `--roadway-overtopping warn|allow` with CLI execution.
The default `ERROR` checks actual reported roadway discharge after execution.
See [roadway coefficient, profile, policy and validation contracts](docs/roadway_overtopping.md).

Project/JSON `units` selects the numerical authoring units: SI geometry in metres and flows in m3/s, or English geometry in feet and flows in ft3/s. The optional project/JSON `display_units` selects display units independently (default: the authored units). The roadway coefficient is always SI. The file stores English geometry and flows independently of its display flag. For machine-readable field units and details, see [unit contracts](docs/unit_contracts.md).

For quick scripting, describe your project in JSON and let the CLI write the `.hy8` file. The same schema is used
by the checked-in `sample_project.json`:

```json
{
  "project": {
    "title": "Culvert Replacement",
    "designer": "River Engineer",
    "units": "EN"
  },
  "crossings": [
    {
      "name": "Crossing A",
      "flow": {
        "method": "min-design-max",
        "minimum": 10,
        "design": 25,
        "maximum": 40
      },
      "tailwater": {
        "constant_elevation": 100.5,
        "invert_elevation": 99.0
      },
      "roadway": {
        "shape": "IRREGULAR",
        "width": 40,
        "surface": "paved",
        "stations": [-20, 0, 20],
        "elevations": [102, 101.5, 102]
      },
      "culverts": [
        {
          "name": "Barrel 1",
          "shape": "circle",
          "material": "concrete",
          "inlet_configuration": "square-edge-with-headwall",
          "span": 4.0,
          "rise": 4.0,
          "inlet_invert_elevation": 98.5,
          "outlet_invert_station": 60.0,
          "outlet_invert_elevation": 98.0
        }
      ]
    }
  ]
}
```

```powershell
python -m run_hy8 build --config project.json --output output/sample.hy8 --overwrite
```

If you pass `--run-exe path\to\HY864.exe` the CLI will immediately call `-OpenRunSave` after writing the project.

To check a configuration without writing a project file:

```powershell
python -m run_hy8 build --config sample_project.json --output ignored.hy8 --validate-only
```

## Tests

Targeted unit tests live under `tests`. Run them with:

```powershell
python -m pytest tests
```

## Packaging & automation

For a normal installation from PyPI:

```powershell
python -m pip install --upgrade run-hy8
```

For local development, install the source checkout with development dependencies:

```powershell
python -m pip install -e ".[dev]"
```

Local builds use `build_package.bat` or `python scripts/build_library.py`, with
wheel verification described in [verified package builds](docs/packaging.md).
`run_tests.bat` runs pytest and accepts additional pytest arguments.

Eligible, successfully validated merges to `main` are published through the
[automated PyPI workflow](docs/pypi_publishing.md). The release process uses a
tag-scoped verified wheel rather than committing distribution artifacts.

## License

This project is licensed under the [Sustainable Use License v1.0](LICENSE)
(`SUL-1.0`).

The software may be used and modified for personal, non-commercial, and internal
business purposes, including commercial professional and consulting work where the
software itself is not provided as a commercial product or service.

Commercial distribution, incorporation into software supplied commercially to third
parties, or provision of the software or its functionality as a paid hosted service,
SaaS, or API is not permitted under the free licence. See the `LICENSE` file for the
governing terms.

## Contributing

Contributions are welcome! If you would like to contribute to the project, please follow the guidelines in [`docs/agents.md`](docs/agents.md). It is recommended to first open an issue to discuss any planned changes.

Before submitting a pull request, please ensure your changes are `pyright`-clean and that all tests pass. To get started with the development environment:

```powershell
pip install -e .[dev]
```

## Development Notes

Coding agents and contributors should follow the conventions in [`docs/agents.md`](docs/agents.md), including the
project-wide expectation for explicit type hints and `pyright`-clean changes.

## Current Limitations

- Constant tailwater elevation only: other HY-8 tailwater definitions are flagged so the user can finish in the GUI.
- Intentional roadway overtopping is supported for constant and irregular roadway profiles. The high-level
  hydraulic helpers default to `RoadwayOvertoppingPolicy.ERROR`, which rejects actual parsed roadway discharge
  unless the caller selects `WARN` or `ALLOW`. Tailwater above a roadway crest alone does not imply actual flow.
- The exact HY-8 submergence law for a user-defined roadway discharge coefficient has not been independently
  reconstructed. The adapter has been compared against HY-8, not independently calibrated as a hydraulic solver.
- Elliptical geometry is limited to version-pinned HY-8 catalogued sizes for supported materials.
- The JSON loader supports fundamental flows, roadway geometry and culvert barrels; more specialised
  HY-8 features such as rating curves and irregular channels remain deferred.

## Legacy hy8runner

A separate `hy8runner` implementation lives under `tests/hy8runner` so we can use it for regression comparisons.
It is not published or installed; the supported entry points are the automated regression test
(`tests/test_legacy_regression.py`) and the comparison workflow in `scripts/sample_crossing_compare.py`, both of which
import it via `from .hy8runner.hy8_runner import Hy8Runner`.

Python compatibility evidence: [24 November 2026 record](docs/work/2026-11-24-python311-compatibility.md).

## Spreadsheet batch comparison

Install `python -m pip install "run-hy8[excel]"` on Windows. In a checkout,
use `python -m pip install -e ".[excel]"`. The batch file and
`scripts/batch_hy8_compare.py` call the same library workflow.

```powershell
python -m run_hy8.batch_compare --input results-to-check.xlsx --output comparison.csv --workdir hy8_batches --exe "C:\Program Files\HY-8 8.00\HY864.exe" --max-scenarios 0
```

The default limit is 20 nonzero rows. Use zero for all. The first sheet
requires `internalName`, `Chan ID`, `Q`, `V`, `US_h`, `DS_h`, `Length`,
`n or Cd`, `US Invert`, `DS Invert`, `Height` and `number_interp`. Supply SI
values, elevations on a common datum, Manning's n and a positive integer
barrel count. Check the source first. This comparison assumes circular
concrete pipes with square-edge headwalls. Height is the diameter.
The artificial flat crest sits ten diameters above the upstream invert to
keep the road out of the culvert comparison. Each batch checks for actual
roadway discharge. The separate ryan-tools TUFLOW bridge has its own defaults.

Invalid inputs stop processing. For valid inputs each selected scenario gets
a CSV row, including worker failures. Check the exit code and the status,
message and workdir columns. Repeated runs preserve prior run directories.
A completed comparison replaces the requested CSV even when it includes errors.
Each scenario uses 90%, 100%, and 110% of `Q` for the HY-8 flow range. A range
that collapses at six-decimal cfs precision produces an error for that scenario.
Python callers can check an existing range with `validate_flow_range_precision`.

Use `--spreadsheet-output analyst.csv` with `run-hy8[analyst]` to create a
separate CSV for opening in a spreadsheet. This copy escapes formula-like text
in cells and keeps numeric results numeric. Use the standard `--output` CSV for
machine processing to retain the original text values.

Each HY-8 process has a 600-second timeout. Pass a positive finite number of
seconds as `Hy8Executable(timeout=...)` to change it for a Python caller.
The build CLI runs in a fresh directory and publishes the checked project,
RST and optional RSQL. With `--overwrite`, it moves prior outputs into a
sibling `previous-hy8-*` directory after validation.
