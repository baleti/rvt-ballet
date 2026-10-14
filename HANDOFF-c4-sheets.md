# HANDOFF c4-sheets (written 2026-10-14 at the 80% weekly budget stop; resume 2026-10-18 08:05)

## State (everything committed except the untracked patches/ dir)
- Repo ~/src/rvt-sheets, branch master. Tag `demo-ready` = last smoke-tested commit (f4c2a10 + docs-only commits after it: no drawing code changed since).
  Demo: `~/src/rvt-viewer/bin/rvt-view /full/path/FILE.rvt --sheets`  (or `./rvt-sheets serve FILE --port 8810`, page /sheets/#local).
- Caches (~/.cache/rvt-sheets, key = file content + rvtsheets drawing code, NOT the reader): warmed and smoke-tested for 2020 Residential,
  2020 Commercial, 2024 Snowdon Structural, 2026 Construction template (0 failed drawings). ANY edit to rvtsheets/*.py (except server.py, warm.py,
  cache.py, drawings.py, pdf.py, __init__.py) changes the key: re-run warm + smoke and re-tag before the next demo.
- Running: nothing (no local servers, no remote-host jobs). remote-host jobs share unit names with other agents: use unique names (`sheets-...`).
- Uncommitted idea saved as patch: patches/grid-default-bubble-end.patch (default grid bubble end when a grid has no per-view extent: north end
  of N-S lines, west end of E-W lines; fixes the writer-made file's GA/GB bubbles; NOT tested - apply with `git apply`, then compare on Commercial
  plan 32 (S-GRID-IDEN recall must stay >= 0.93) and 2026_finished_spec_example Plan L1 (303749), then warm + smoke).

## Commands
- Warm demo files: `./rvt-sheets warm FILES... [--remote-host] [--refresh]`; smoke: `systemd-run --user --scope -p MemoryMax=3G -p CPUQuota=300% tools/smoke.sh FILE`
  (fails if warm recorded failed drawings); robustness: `.venv/bin/python tools/robust.py FILE 3 4`; full sweep on remote-host: `tools/robust_all.sh OUT.jsonl`
  (78/78 corpus files OK on 2026-10-13); fidelity: `tools/fid_all.sh OUTROOT` (remote-host) / `tools/fid_images.py FILE EXPORTDIR OUTDIR`;
  DXF single view: `tools/compare_dxf.py FILE VIEWID REVIT.dxf --register` (hatch layers excluded, our side clipped to the crop).
- PDF: `./rvt-sheets pdf FILE OUT.pdf`; timing table: `tools/timing.py FILE...`.

## Fidelity numbers (remote-host job fid9, final code of 2026-10-13, mean per class; SSIM / DXF precision / recall)
Residential: sheets .80; plans .77 / .60 / .82; sections .73 / .61 / .63; drafting .82 / .80 / .70; 3D .47.
Commercial:  sheets .76; plans .78 / .78 / .86; sections .77 / .57 / .53; 3D .69.
New annotation test file (writer): 2026_finished_spec_example.rte, Plan L1 (303749): SSIM .976, DXF P .94 R .93 (out/fid_fa).

## Open problems (biggest first)
1. Level 2 plans of the writer test file (2608 'Level 2', 2614, 303759 'Plan L2'): walls almost absent (A-WALL recall 0.007, stairs 0.40, DXF R 0.31): look at
   plan view range / wall heights on level 2 (cut plane 18.9 ft from level 355 + offset) vs Revit's DXF (gt_views/2026_fa_out/2608.dxf).
2. Elevation marker diamonds (Plan L1 in Revit shows 2 diamond markers; we draw none): check InteriorElev visibility rules for this file.
3. Grid bubble end without per-view extents (patch above); datum level head symbols (quadrant-filled circle) and dash-dot level lines.
4. Snowdon section markers: Revit lists all 6 only in the one plan with unlimited depth (Top of Footing); we draw ~90 spurious ones in other plans
   (study data: out/secrows.json via the script in this handoff's history; rule currently = plan view range vs section vertical extent + crop).
5. Commercial/Residential sections: Revit exports some wall patterns as lines (layers A-WALL-PATT, A-FLOR-HRAL), we compare hatch-free; wall layers
   (compound structure strips) only for straight walls; column plan symbols (A-DETL-MBND recall 0.45).
6. Not drawn: area/path reinforcement, graphical column schedules, spot elevations, revision clouds, linked models, view-template drawing verified,
   design options, dimension alternate units; stacked-wall layers; thumbnails of 3D views are software-shaded (no shadows/textures).
7. Reader requests open in NEEDS-FROM-READER.md item 3 (type built-in values in rvt_params.symbol_params).
8. Snowdon warm takes ~10 min locally (remote-host preferred: `./rvt-sheets warm --remote-host FILE`).
