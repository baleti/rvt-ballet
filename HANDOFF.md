# rvt-sheets handoff (c5-sheets, 2026-10-15 ~14:30)
Older context: HANDOFF-c4b-sheets.md, HANDOFF-c4-sheets.md, HANDOFF-c2-sheets.md. Details: PROGRESS.md (section 2026-10-15 c5-sheets), FEATURE-AUDIT.md.

## Trees (rule unchanged)
- ~/src/rvt-sheets = DEMO tree (master, caches warm for the OLD drawing code, demo-ready tag untouched). Do NOT edit.
- ~/src/rvt-sheets-dev = dev worktree (branch dev, all c5 work committed; HEAD "underlay: plan symbols ..."). Caches are keyed by file + drawing code,
  not by path, so warming from the dev tree fills the key master will have after the merge.

## State right now
- Running: out/c5/warm_all.sh (remote-host, nice 19, `./rvt-sheets warm FILE --workers 2 --mem 3G`, one file at a time: Residential, Commercial, 2026
  Construction template, Snowdon 2024 Structural, Snowdon 2026 Facades) -> out/c5/warm_all.log ends with ALLDONE. DO NOT edit rvtsheets/*.py while it
  runs (changes the cache key; drawings.py, warm.py, cache.py, server.py, pdf.py, __init__.py are exempt).
- Release steps once ALLDONE and no failed drawings: (1) smoke each demo file: `systemd-run --user --scope -p MemoryMax=3G -p CPUQuota=300% tools/smoke.sh FILE`
  (run from the dev tree on the dev code), (2) in ~/src/rvt-sheets: `git merge dev`, check `./rvt-sheets` cache.json says current key for the 5 files,
  smoke again from the demo tree, (3) `git tag -f demo-ready`. Orchestrator rule: do NOT merge before the smoke test passes.
- remote-host: h1dev.sh jobs (dxf1 table, later a robust sweep of the final code: tools/robust_all.sh) wait for remote-host MemAvailable >= 11 GB (fid9/par3 of
  c5-geometry hold it). robust1 (78 files, older dev code) was clean 78/78.

## Next (biggest first)
1. Finish release (above). Then robust sweep of the final code on remote-host (`tools/h1dev.sh sheets-robust2 tools/robust_all.sh $PWD/out/robust2/robust.jsonl`).
2. Snowdon: Revit exports (NEEDS-FROM-ORACLE, job 0190) -> `~/src/rvt-qa/.venv/bin/python ~/src/rvt-qa/qa-view FILE VID --svg out.svg` and
   tools/fid_images.py; open: dims 595385/6 and beam 640539 hidden by an unknown Revit rule, wall/column tags, hatch, linked models (6 RvtLinkInstance).
3. Residential building section 228085 (DXF P/R 0.63/0.79): roof, cabinets/windows missing in ours (Revit-only), extra projection lines.
4. Topography contours in plans (Site plan 29237 C-TOPO recall 0.14; contour spacing elements: primary step 10, secondary 1 ft; saved m_contourCache holds
   only some contours), property lines (C-PROP-LINE), stairs path UP/DN text, level head quadrant fills, appliance labels ('REF.', 'DW').
5. Fidelity items not started: area/path reinforcement bar by bar, graphical column schedules, perspective 3D, dimension alternate units, revision clouds.

## Commands
- single view: `.venv/bin/python tools/view_svg.py FILE VID out.svg` (then rsvg-convert -w 1800 -b white out.svg out.png); sheet: tools/sheet_full.py FILE OUTDIR SHEETNO
- QA: out/c5/qa.sh FILE VID (render + qa-view + missing/extra text by layer); DXF P/R: tools/compare_dxf.py FILE VID REVIT.dxf --register; overlay: tools/dxf_overlay.py
- element sets: tools/check_elements.py FILE [VID]; out/c5/ce_all.sh (4 files, baseline out/c5/ce_base.txt: ALL P 0.9678/R 0.9736 -> 0.9691/0.9737)
