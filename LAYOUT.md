# Repository layout

One repository for everything. Each folder keeps its own internals (README, tests, wrappers).

| folder | what |
|---|---|
| `rvtballet/`, `rvtviewer/`, `bin/` | viewer, command line (`bin/rvt-ballet`), queries, save gate frontend |
| `rvt-sheets/` | sheets and views drawn from the .rvt file alone (python package `rvtsheets`, wrapper `rvt-sheets`) |
| `reader/` | the research code that decodes the Revit binary format (reader, geometry, parameters, schema work), with its notes in `reader/docs/` |
| `savegate/` | safety gate for writing .rvt/.dwg files (backup, verify, atomic write) |
| `rvt-extract/` | text and family extraction (`rvtx`) |
| `rvt-core/` | Rust fast path for the reader |
| `rvt-qa/` | automated visual diff QA tooling |
| `tools/` | repository tools, including `publish_scan.py` (pre-push guard) |
| `docs/handoffs/` | historic working notes of the development agents |

Not in the repository: Autodesk sample files, Revit-made reference PDFs and PNGs, comparison images, caches, bulk research output.
Run `./install-links.sh` once after cloning (the tools find each other through `~/src/<name>` and `~/rvt-research`).
