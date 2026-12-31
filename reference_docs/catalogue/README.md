# Complete HY-8 ShapeDB catalogue extraction

Extracted on 7 October 2026 from the retained HY-8 8.0.1.2 database.

## Files

- `shape_catalogue.json`: every dataset and group, including geometry arrays,
  inlet coefficients, dimension defaults, names, units, attributes and empty
  string slots. Also contains a derived index of explicit size tables.
- `catalogue_sizes.csv`: one row per explicit catalogue size; parameter columns
  retain native values. Missing columns mean the parameter is absent from that
  table, not zero.
- `catalogue_parameters.csv`: one row per size and parameter, with native units
  system, English/metric unit labels and exact HDF5 data path.
- `manifest.json`: source identity and hashes of the three generated artifacts.

The JSON is the complete extraction. CSV files are browsing aids and cover only
explicit `Categories/.../Parameters` tables. Shapes such as Circular and
Concrete Box that do not contain these tables are still fully extracted in the
JSON. No catalogue was invented for them.

## Scope and verification

- Source size: 4,370,624 bytes.
- Source SHA-256:
  `2479e9444feaff529313e18a1b26fc2de4f6b6c541db58477da6bebc602164a7`.
- 1,344 datasets and 884 groups including the root.
- 33 explicit catalogue tables, containing 1,077 size rows.
- Every dataset's encoded raw bytes were reconstructed and compared byte for
  byte with the original HDF5 dataset. Fixed-width strings and float32 values
  retain their exact stored representation in `raw_c_order_base64`.
- Re-extraction from the installed database was compared with the saved files.

Native names-array ordering is retained, including blank slots. JSON object key
order and HDF5 group iteration order do not establish GUI enumeration values.
CSV row indices are zero-based source-array indices, not proven project-card
identifiers. Missing unit labels are left empty rather than inferred.

The database's `File Version` is stored as `-1`; the HY-8 executable version is
external provenance, not inferred from that dataset.

## Elliptical catalogue findings

| Material | Size rows | Native units system | Geometry array shape |
| --- | --- | --- | --- |
| Concrete | 23 | English | `[19, 3, 23]` |
| Steel or Aluminum | 40 | English | `[19, 3, 40]` |

Both tables are at
`/Elliptical/<material>/Categories/Category 1/Sub Category 1`.
Their parameter order is `Span`, `Rise`, `Area`, `Mannings n`, `Br`, `Tr`,
`Cr`, `B`, followed by two blank slots in the raw names dataset.
Span/rise and the named geometry parameters carry English `in` labels;
area carries `ft^2`. `Mannings n` has no unit-label datasets.
Metric labels describe display units; the stored catalogue values remain
English values.

Concrete row index 8 is **60 in span x 38 in rise**, corresponding to
1.524 m x 0.9652 m. This confirms that the earlier horizontal test dimensions
are present in the catalogue. The reversed 38 x 60 pair is not separately
listed in this concrete table. Neither this absence nor the raw geometry
arrays establishes whether/how the GUI supports rotating that selection.

The geometry arrays are preserved without assigning coordinate-column meanings
or coordinate units. Their last-axis lengths match the catalogue row counts;
the GUI `BARRELDATA`/`BARRELGEOMETRY` mapping still requires evidence from
GUI-selected and saved catalogue entries. This extraction makes no production
support or hydraulic-validity claim.

## Pipe Arch catalogue

The offline runtime snapshot in `src/run_hy8/_pipe_arch_catalogue.csv` contains
every row with a `/Pipe Arch/` table path in `catalogue_sizes.csv`. It keeps
the full HDF5 table path, zero-based source row, and the eight native parameters.
The source pin is the same HY-8 8.0.1.2 ShapeDB hash listed above.

| Material | Tables | Rows |
| --- | ---: | ---: |
| Concrete | 1 | 17 |
| Steel or Aluminum | 4 | 51 |
| Steel Structural Plate | 3 | 66 |
| Aluminum Structural Plate | 2 | 92 |

All ten tables store English values. Span, Rise, Br, Tr, Cr and B are in
inches, Area is in square feet, and Manning's n carries no unit label.
Filtering the reference CSV to Pipe Arch and retaining
`table_path,row_index_zero_based,Span,Rise,Area,Mannings n,Br,Tr,Cr,B`
reproduces the runtime rows in source order.

Span and rise can repeat across tables for the same material. For example,
the 73 in × 55 in Steel or Aluminum entry occurs at row 2 in Category 1,
Sub Category 3, and at row 5 in Category 2, Sub Category 3. Their areas and
geometry differ. The lookup returns both rows with their respective table
paths so the caller can select a source entry. The catalogue and its units
establish the offline data contract. HY-8-saved projects and native results
are needed to establish the project-file and hydraulic contracts.

## Arch and metal box catalogues

The offline runtime snapshot in `src/run_hy8/_arch_box_catalogue.csv`
contains these rows from the same pinned ShapeDB.

| Shape | Material | Tables | Rows |
| --- | --- | ---: | ---: |
| Concrete Open-Bottom Arch | Concrete | 13 | 319 |
| High-Profile Arch | Corrugated Aluminum | 1 | 36 |
| High-Profile Arch | Corrugated Steel | 1 | 36 |
| Low-Profile Arch | Corrugated Aluminum | 1 | 26 |
| Low-Profile Arch | Corrugated Steel | 1 | 26 |
| Metal Box | Corrugated Aluminum | 1 | 87 |
| Metal Box | Corrugated Steel | 1 | 136 |

Filter `catalogue_sizes.csv` to these shape paths and keep the columns
`table_path,row_index_zero_based,Span,Rise,Area,Span To Rise,Notes,Max Span,Bottom Span`
in source order to reproduce the snapshot. Stored values are English. Span,
Rise, Max Span and Bottom Span are in feet, and Area is in square feet.
The profile arch tables carry both Max Span and Bottom Span. Concrete
open-bottom tables carry Span To Rise with a source unit label of `%`. The
snapshot preserves the stored value as-is, including values that differ
from the ratio of the stored Span and Rise columns. All 108 nonempty concrete
notes are retained. The API represents blank concrete notes with an empty
string and parameters absent from a table with `None`.

Dimension matches preserve distinctions in the source. For example, the
22 ft Max Span × 14 ft Rise pair in High-Profile Arch, Corrugated Steel
maps to rows 3 and 5 with 19 ft and 20 ft Bottom Span, respectively.
Some rows repeat every recorded length. Native project selectors, geometry
array interpretation and hydraulic behaviour require separate evidence.

## Reproduce

Run `python scripts/generate_arch_catalogues.py` to rebuild both packaged CSVs from the pinned size export. The script checks the original manifest digest after restoring CSV line endings.


From the repository root, using Python with `h5py` and `numpy` installed:

```powershell
python scripts/extract_shape_catalogue.py
```

These libraries are development extraction dependencies; they were not added
to the runtime package. The extractor fails on unexpected native dtypes,
non-vector parameter tables or inconsistent parameter row counts.

To extract another copy for comparison:

```powershell
python scripts/extract_shape_catalogue.py --source 'C:\Program Files\HY-8 8.00\ShapeDB.dat' --output '<comparison-directory>'
```

For an individual dataset, decode `raw_c_order_base64` with Python's `base64`,
then use `numpy.frombuffer(..., dtype=record['dtype']).reshape(record['shape'])`.
Decoded `values` are provided for browsing; raw bytes are authoritative for
exact native representation.
