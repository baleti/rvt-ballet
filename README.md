# rvt-sheets

Revit sheets and views drawn from the .rvt file alone (no Revit, no vendor SDK): title blocks, viewports, plans, sections/elevations,
drafting views, legends, orthographic 3D, annotations (text, dimensions, tags, grids/levels), view filters/overrides/templates,
phases, line weights/patterns, fill patterns. Uses the reader in ~/rvt-research (read-only). Fidelity numbers: PROGRESS.md; coverage: COVERAGE.md.

## Demo (any .rvt / .rte, Revit 2020-2026)
Standalone (fallback; prints the URL, opens nothing):

    ~/src/rvt-sheets/rvt-sheets serve ~/rvt-research/corpus/2020/20_Residential_Sample_Project.rvt --port 8810
    # then open http://127.0.0.1:8810/sheets/#local

Other examples:

    ~/src/rvt-sheets/rvt-sheets serve ~/rvt-research/corpus/2020/18_rst_basic_sample_project.rvt --port 8811
    ~/src/rvt-sheets/rvt-sheets serve ~/rvt-research/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt --port 8812

Caching: every rendered sheet/view is stored in ~/.cache/rvt-sheets/<key>/ (key = file content hash + reader version + rvtsheets version).
The first open of a sheet renders it (seconds; e.g. Residential A-2 10.7 s), every later open - also after restarting the server - is served
from disk (A-2: 0.002 s) and the model is not even decoded when the requested drawings are cached. To prepare a demo, open each sheet once.
There is no `warm` (bulk pre-render) command yet.

The page shows a progress card (stage + percentage) while the reader parses the file (seconds for small files, a few minutes for the
first open of a 50 MB model; later opens use the reader's cache), then the sheet list (or the view list for files without sheets) and the
first sheet. Click any sheet or view; mouse wheel zooms, drag pans. Drawn SVGs are cached in ~/.cache/rvt-sheets/.

Inside the viewer (session 187 mounts the sub-app, see HOOKS.md): `/sheets/#<model id>` on the viewer's own port.

Batch / files:

    .venv/bin/python tools/sheet_full.py FILE.rvt OUTDIR [SHEET_NUMBER...]   # sheets -> OUTDIR/<number>.svg
    .venv/bin/python tools/view_svg.py FILE.rvt VIEW_ID OUT.svg               # one view
    rsvg-convert -f pdf OUTDIR/A-2.svg -o A-2.pdf                            # PDF

## Setup
    python3 -m venv --system-site-packages .venv && .venv/bin/pip install shapely numba ezdxf olefile mapbox_earcut

## Layout
rvtsheets/reader.py (reader adapter) / decode.py (views, sheets, styles, filters, overrides) / visibility.py (element set per view) /
scene.py (saved graphics walked per view) / viewdraw.py (cut + projection + HLR) / hlr.py / patterns.py / style.py / filters.py / datums.py /
annot.py (dimensions, tags) / units.py / sheet.py (title blocks, viewport titles) / compose.py (sheet SVG) / server.py (aiohttp sub-app) / web/index.html.
Validation tools: tools/check_settings.py, check_elements.py, compare_img.py, compare_dxf.py, fid_images.py, robust.py. Oracle jobs: oracle/.
