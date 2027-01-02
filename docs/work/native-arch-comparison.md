# Windows native HY-8 comparison for arches and metal boxes

ARC-09 and ARC-19 cover future comparison using GUI-saved projects in HY-8 8.0.1.2.
The checked-in tests use synthetic evidence. Native runs and independent
hydraulic comparisons remain pending.

## Prepare the cases

From the repository root, install the development dependencies and generate
the plan. PowerShell 7 writes the redirected JSON as UTF-8 by default.

```powershell
python -m pip install -e ".[dev]"
python -m pytest -q tests/test_native_arch_comparison.py
python scripts/compare_native_arch_cases.py prepare --templates .\evidence > arch-plan.json
```

The prepare command works without Windows or a local HY-8 installation. It
checks the retained ShapeDB export against its pinned digest and prints the
planned inputs, native parameters, combined SI dimensions, sampled geometry
flags, source paths and a manifest template for each case. Use `--case CASE_ID`
to select a case. Repeat the option to select several.

| Case ID | ShapeDB selection |
| --- | --- |
| `pipe-arch-concrete` | Pipe Arch, Concrete, Category 1/Sub Category 1, row 0, 18 x 11 in |
| `pipe-arch-steel-plate` | Pipe Arch, Steel Structural Plate, Category 1/Sub Category 1, row 17 |
| `pipe-arch-73x55-c1` | Pipe Arch, Steel or Aluminum, Category 1/Sub Category 3, row 2, 73 x 55 in |
| `pipe-arch-73x55-c2` | Pipe Arch, Steel or Aluminum, Category 2/Sub Category 3, row 5, 73 x 55 in |
| `metal-open-bottom-arch` | Arch, Open Bottom, Corrugated Steel, Category 1/Sub Category 1, row 9 |
| `concrete-open-bottom-arch` | Concrete Open-Bottom Arch, Concrete, Category 1/Sub Category 1, row 0 |
| `high-profile-19-ft-bottom` | High-Profile Arch, Corrugated Steel, Category 1/Sub Category 1, row 3, 22 ft 10 in max span, 14 ft 7 in rise, 19 ft 10 in bottom span |
| `high-profile-20-ft-bottom` | High-Profile Arch, Corrugated Steel, Category 1/Sub Category 1, row 5, 22 ft 11 in max span, 14 ft rise, 20 ft bottom span |
| `low-profile-arch` | Low-Profile Arch, Corrugated Steel, Category 1/Sub Category 1, row 0 |
| `metal-box` | Metal Box, Corrugated Aluminum, Category 1/Sub Category 1, row 0 |

The two 73 x 55 in pipe arches have different native area and geometry values.
Review each against its own table and zero-based source row. The two
high-profile rows have the same whole-foot max span and rise fields.
The companion inch fields distinguish their actual selections. Keep any
sampled geometry findings in the review and describe a defensible geometry
basis for the independent comparison.

## Additional diagnostic selections

The expanded plan has 42 selections and 126 flow points including the ten above.
Use a fresh directory for `--templates`. It creates the plan and unfilled
case manifests and refuses to overwrite an existing directory. The following
selections probe the concrete offset, box dimensions and ledge, duplicate or
missing open-bottom samples, arch endpoints and pipe tangency problems
in the [register](../arch_register.md). C and S identify category and
subcategory. All row indices start at zero.

| Case ID | Shape and material | C/S | Row |
| --- | --- | --- | ---: |
| `concrete-48-low` | Concrete Open-Bottom Arch, Concrete | 11/1 | 0 |
| `concrete-48-plus6` | Concrete Open-Bottom Arch, Concrete | 11/1 | 2 |
| `concrete-54` | Concrete Open-Bottom Arch, Concrete | 12/1 | 11 |
| `concrete-60` | Concrete Open-Bottom Arch, Concrete | 13/1 | 22 |
| `steel-box-small` | Metal Box, Corrugated Steel | 1/1 | 0 |
| `steel-box-large` | Metal Box, Corrugated Steel | 1/1 | 135 |
| `aluminum-box-rise` | Metal Box, Corrugated Aluminum | 1/1 | 72 |
| `aluminum-box-ledge` | Metal Box, Corrugated Aluminum | 1/1 | 83 |
| `steel-open-rise` | Arch, Open Bottom, Corrugated Steel | 1/1 | 39 |
| `steel-open-second` | Arch, Open Bottom, Corrugated Steel | 1/1 | 42 |
| `aluminum-open-second` | Arch, Open Bottom, Corrugated Aluminum | 1/1 | 42 |
| `aluminum-open-empty` | Arch, Open Bottom, Corrugated Aluminum | 1/1 | 39 |
| `steel-open-rounding` | Arch, Open Bottom, Corrugated Steel | 1/1 | 0 |
| `low-profile-ends` | Low-Profile Arch, Corrugated Steel | 1/1 | 21 |
| `high-profile-mirror` | High-Profile Arch, Corrugated Aluminum | 1/1 | 3 |
| `high-profile-base-steel` | High-Profile Arch, Corrugated Steel | 1/1 | 18 |
| `high-profile-base-aluminum` | High-Profile Arch, Corrugated Aluminum | 1/1 | 18 |
| `pipe-domain` | Pipe Arch, Steel or Aluminum | 1/1 | 0 |
| `pipe-backtrack` | Pipe Arch, Steel or Aluminum | 1/1 | 1 |
| `pipe-sidepoint` | Pipe Arch, Steel or Aluminum | 1/3 | 7 |
| `pipe-repeat` | Pipe Arch, Steel Structural Plate | 2/1 | 22 |
| `pipe-area-excess` | Pipe Arch, Aluminum Structural Plate | 2/1 | 0 |
| `al-box-21` | Metal Box, Corrugated Aluminum | 1/1 | 21 |
| `al-box-26` | Metal Box, Corrugated Aluminum | 1/1 | 26 |
| `steel-box-1` | Metal Box, Corrugated Steel | 1/1 | 1 |
| `steel-box-8` | Metal Box, Corrugated Steel | 1/1 | 8 |
| `steel-box-32` | Metal Box, Corrugated Steel | 1/1 | 32 |
| `al-plate-7` | Pipe Arch, Aluminum Structural Plate | 1/1 | 7 |
| `pipe-s1-11` | Pipe Arch, Steel or Aluminum | 1/1 | 11 |
| `pipe-s3-9` | Pipe Arch, Steel or Aluminum | 1/3 | 9 |
| `pipe-s3-10` | Pipe Arch, Steel or Aluminum | 1/3 | 10 |
| `pipe-s3-11` | Pipe Arch, Steel or Aluminum | 1/3 | 11 |

An empty or inconsistent offline profile is a reason to check the GUI.
If the selection is unavailable, document it and leave it pending.
Do not substitute another row or infer a reference from the fitted curves.
Use the same `--case` selection when preparing and executing a subset.

### Fixed-flow sensitivity targets

The [offline sweep](https://github.com/Chain-Frost/ryan-culverts/blob/4f6aea02973d6ee64ba5e7966388051c82abda71/docs/research/arch_sensitivity.md)
identified 18 changes in normal-flow capacity classification on 15 rows.
The plan includes those discharges and the largest comparable normal-depth
difference on each row, rounded to 0.001 m³/s. Record the actual GUI input
precision and use the same flow for the independent reference. To investigate
these specific assumptions use 1% slope and uniform Manning n of 0.024
where supported. These are sensitivity inputs only. At a rounded threshold
the section classification may change. Do not infer an expected HY-8 flow
type or headwater from a normal-flow calculation. Leave any unsupported
or overtopped comparison pending and retain the evidence.

| Case | Capacity classification changed at discharge (m³/s) |
| --- | --- |
| `steel-open-rise` | 37.873, 41.166 |
| `al-box-21` | 11.210 |
| `al-box-26` | 13.638 |
| `aluminum-box-rise` | 75.146 |
| `steel-box-small` | 3.770 |
| `steel-box-1` | 5.980 |
| `steel-box-8` | 4.316 |
| `steel-box-32` | 6.271 |
| `al-plate-7` | 11.570, 12.576 |
| `pipe-repeat` | 89.616, 94.097 |
| `pipe-s1-11` | 6.127 |
| `pipe-sidepoint` | 12.965 |
| `pipe-s3-9` | 17.480 |
| `pipe-s3-10` | 20.030 |
| `pipe-s3-11` | 22.852 |

## Capture the GUI project and independent reference

1. Confirm the GUI and runner use HY-8 8.0.1.2 and retain evidence of the
   observed GUI version. The runner verifies the executable FileVersion
   through Windows PowerShell and checks the ShapeDB next to the executable
   against the 8.0.1.2 source pin. It records the checked version and digest.
2. Create each project in the HY-8 GUI, with SI display units and one crossing
   and culvert named as shown in the plan. Enter its three user-defined flows
   and the specified station, invert, tailwater and flat roadway values.
   Use a straight inlet that is supported for the selected shape/material.
   Keep one barrel with no roadway flow or overtopping at the target flows.
   Save the original GUI project as `<evidence>/<case-id>/gui.hy8`. Record
   the full catalogue selection, exact inlet and any other applicable options,
   roughnesses, section dimensions and bed or embedment treatment where
   applicable. Retain a GUI review file or an archive of screenshots and notes.
   Zero-based row indices identify offline source records. HY-8 project
   selectors are established by the saved GUI project and supporting evidence.
   Verify the selected material, category, subcategory and table row manually
   in the GUI, including dimensions and shape-specific settings. The runner
   checks the saved project header and crossing and culvert names.
3. Obtain an independent hydraulic reference for the same section, inlet,
   roughness, barrel arrangement, datums, boundary conditions and flow targets.
   Retain its inputs, source and original outputs as a file or archive.
   Describe the comparison basis and any applicable numerical limitations.
   A normal-depth-only calculation cannot establish comparable crossing
   headwater. Results from the candidate execution cannot serve as its
   independent reference. Leave cases pending if comparable reference
   evidence is unavailable.
4. If you did not use `--templates`, copy each case's `manifest_template` to
   `<evidence>/<case-id>/case.json` as UTF-8 JSON. Keep the plan's prescribed
   input fields, fill the GUI and reference provenance fields, and provide
   the exact reviewed settings in both `inputs` objects. For example,
   `section_geometry` identifies the selected row, dimensions, units,
   interpretation and material geometry details. Put site, roadway,
   loss options and open-bottom treatment or other applicable settings in
   `additional_settings`. The two completed input records must agree.
   The GUI and reference evidence names are filenames in the case directory.
   Use distinct supporting artifacts. Record each SHA-256 digest in
   lowercase and retain the evidence corresponding to that digest.

```powershell
(Get-FileHash -Algorithm SHA256 -LiteralPath ".\evidence\pipe-arch-concrete\gui.hy8").Hash.ToLowerInvariant()
```

Fill each reference row's headwater elevation in metres at the agreed
datum, culvert and roadway discharge in cubic metres per second, and culvert
outlet velocity in metres per second. Preserve plan flow order. Choose the
absolute tolerances before native execution and record the basis, including
source precision and any justified limits of the comparison. These cases
expect positive culvert flow and velocity, headwater elevation above the
inlet invert, zero roadway flow and a mass balance within 0.015 m3/s,
which allows for the native report rounding of three discharge fields.

## Execute and retain evidence

```powershell
python scripts/compare_native_arch_cases.py run --evidence .\evidence --output .\arch-comparison-001 --exe 'C:\Program Files\HY-8 8.00\HY864.exe'
```

Supply a fresh output directory for each run. Each case copies the original
GUI project and evidence, then runs `-OpenRunSave` on a separate copy without
result sidecars. The runner requires a successful exit, a new nonempty RST
summary with declared SI units, one crossing and culvert, and unique reported
rows at each target flow using the RST rounding tolerance. It retains the
RST, RSQL when produced, and other written files. Any reported flow type is
retained as a diagnostic. The hydraulic comparison covers the four numeric
metrics listed above.

Review `comparison.json` for per-metric native and reference values, signed
deltas, tolerances and case status. It also records the exact command,
executable and source hashes, process output and artifact hashes. A case can
report `matched`, `discrepancy`, `invalid_or_missing_evidence`, or
`native_run_failed`. The command returns a nonzero status when any selected
case fails to match. Keep the raw evidence alongside the JSON and document
any discrepancies as observed. Matching the chosen cases establishes
evidence for their reviewed geometry, boundary conditions, flow range and
outputs. Broader shape coverage requires its own evidence.

Record the tested Git branch and commit, HY-8 build, exact command, reference source
versions, comparison status for each case and evidence location in the
Windows follow-up. Post the findings to the existing run-hy8 PR #36 when
authorized.
