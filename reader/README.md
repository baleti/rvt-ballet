# rvt-ballet reader

The reader is a read-only Python decoder for Revit files (`.rvt`, `.rfa`,
`.rte`, and `.rft`). It reads file data directly without running Revit or using
a vendor SDK. It decodes element records, parameters, and saved geometry.

## Measured results

- **Element records.** The documented checks report 100.00% exact for the
  2020–2023 samples, 99.77% for 2024, and 99.84% for both 2025 and 2026.
  Revit reported 186, 119, and 119 additional bare elements for 2024, 2025,
  and 2026 respectively, with no corresponding IDs found in the files.
- **Geometry.** The 2020–2026 table covers 60 of 61 reference files. It reports
  99.5% accurate for FamilyInstance (14,435 placed instances), 99.3% for SWall,
  99.4% for RoomElem, 97.6% for Toposolid, and 100% for Ceiling, Floor,
  ProfileRoof, SiteSurface, and MEP curves. The acceptance criteria use
  bounding-box intersection over union of at least 0.95, volume error within
  2%, surface area error within 3%, and centroid error within 1% of the
  bounding-box diagonal. See [NOTES.md](docs/NOTES.md) for the measured table
  and [ACCEPTANCE.md](docs/ACCEPTANCE.md) for the full criteria.
- **Earlier geometry samples.** For 15 files from 2017–2019 compared with
  Revit 2020 or 2021 dumps of the same models, the reported rates were 99.8%
  for FamilyInstance (5,798 instances), 99.1% for SWall, 99.4% for RoomElem,
  and 100% for the other classes in that comparison. See
  [READER-STATUS.md](docs/READER-STATUS.md).
- **Parameters.** The October 22 run reproduced 97.1% of 8,976,010 reference
  values exactly across 60 files with geometry-derived values enabled.
  The exact rates for 2020 through 2026 were 97.2%, 97.4%, 97.4%, 97.3%,
  96.7%, 97.3%, and 96.1%, respectively. See [NOTES.md](docs/NOTES.md).

## Module map

- `rvtfmt.py` strips stream page framing and inflates gzip data.
- `fmt_parser.py` parses class schemas from `Formats/Latest`.
- `export_schemas.py` exports schema JSON and compares classes across versions.
- `rvt_scan.py` reads the element table and scans for record headers.
- `rvt_decode.py` decodes element records.
- `rvt_inventory.py` builds an element inventory.
- `rvt_elements.py` extracts sheet information.
- `rvt_entities.py` extracts element records and fields.
- `rvt_es.py` finds extensible storage schemas.
- `g103_get.py` indexes and retrieves saved-graphics records.
- `g103_h.py`: see docs.
- `g103_geo.py`: see docs.
- `g103_all.py`: see docs.
- `rvt_geometry.py` exposes element geometry and boundary representations.
- `rvt_elemmesh.py` builds element meshes from saved geometry.
- `rvt_mesh.py` tessellates surfaces and measures meshes.
- `rvt_curves.py` evaluates curves.
- `rvt_geom.py` handles geometry helpers such as curve length and MEP dimensions.
- `rvt_geomparams.py` computes geometry-derived parameters.
- `rvt_params.py` reads stored parameters and derives additional values.
- `rvt_materials.py` reads materials, appearance assets, and embedded images.
- `rvt_worksets.py` reads worksets and element assignments.
- `rvt_repeating.py` reads repeating detail components.
- `rvt_viewdisp.py` reads view display and clipping settings.
- `rvt_xcache.py` provides access to cached decoded data.
- `rvt2text.py` extracts text for indexing.
- `rvtreader/__init__.py` marks the package root.
- `rvtreader/api.py` contains the package API.
- `rvtreader/cache.py` contains cache code.
- `rvtreader/catalog.py`: see docs.
- `rvtreader/cli_main.py` contains CLI entry point code.
- `rvtreader/cli.py` contains CLI code.
- `rvtreader/prune.py`: see docs.
- `rvtreader/q.py`: see docs.
- `rvtreader/recoll.py` contains Recoll integration code.
- `rvtreader/rows.py`: see docs.
- `rvtreader/sqlq.py`: see docs.
- `rvtreader/sqlvt.py`: see docs.

See [GEOMETRY_API.md](docs/GEOMETRY_API.md) for geometry return values and units.

## Tests and query CLI

Regression tests are under `tests/`. The supplied docs describe corpus and
oracle comparisons, but give no command for running the regression suite.
Query CLI modules are under `rvtreader/`. The supplied docs give no query CLI
invocation.

## Repository contents and provenance

Revit sample files, Revit-produced reference dumps, and lab output are
deliberately excluded from the public repository.

The decoder comes from the project's own file-format analysis. Revit-produced
oracle output was used to check results and derive lookup data. The reader
contains no vendor SDK material. See [NOTES.md](docs/NOTES.md) for provenance.

## Licence

Licence to be specified.
