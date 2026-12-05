# rvt-sheets handoff (c5-sheets, 2026-10-15 ~14:30)
Older context: HANDOFF-c4b-sheets.md, HANDOFF-c4-sheets.md, HANDOFF-c2-sheets.md. Details: PROGRESS.md (section 2026-10-15 c5-sheets), FEATURE-AUDIT.md.

## Trees (rule unchanged)
- ~/src/rvt-sheets = DEMO tree (master, caches warm for the OLD drawing code, demo-ready tag untouched). Do NOT edit.
- ~/src/rvt-sheets-dev = dev worktree (branch dev, all c5 work committed; HEAD "underlay: plan symbols ..."). Caches are keyed by file + drawing code,
  not by path, so warming from the dev tree fills the key master will have after the merge.

## State right now (2026-10-15 19:35)
- RELEASED: dev merged into master (fd065c3), demo-ready moved to fd065c3. All 5 demo files warmed with the current key (Residential a56d7da3, Commercial b788dee0,
  2026 template 5e97765b, Snowdon 2024 Structural 81d21e1f, Snowdon 2026 Facades 9cc04a85), 0 failed, smoke OK from the demo tree. ANY edit to
  rvtsheets/*.py (except server.py, warm.py, cache.py, drawings.py, pdf.py, __init__.py) changes the key: re-warm (`out/c5/warm_all.sh`, remote-host nice 19, ~35 min,
  or `./rvt-sheets warm --remote-host FILES`) + smoke + `git tag -f demo-ready` before the next demo.
- Robust sweep of the released code: 78/78 OK (rme_advanced 2017/05 peak RSS 5.5 GB: TODO check underlay occluder / mesh memory).
- Other agents: c2-annot works in ~/src/rvt-sheets-annot (branch annot from dev; tags/text/dims/fonts + CONTROL-API.md): merge its commits into dev when asked.
  c2-vctl = viewer control panel (~/src/rvt-viewer-vctl).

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
- Release smoke additionally: .venv/bin/python tools/snowdon_l2_check.py (numeric guard of the Snowdon L2 demo view, ~15 s; ALL OK on dev 2026-10-16) and qa-regress --dev.

## State 2026-10-17 (c5-sheets)
- master = release 17 (c45fb15), tag demo-ready on it; all 5 demo files warm (cache key = file + drawing code), smoke OK, tools/snowdon_l2_check.py ALL OK.
- Release routine: see memory sheets_c5_state (merge annot into dev -> qa-regress --dev + snowdon_l2_check -> out/c5/warm_h1.sh on remote-host (new log name each time) -> smoke from dev (3.4 s = cache hit) -> merge dev into ~/src/rvt-sheets -> smoke + check -> git tag -f demo-ready).
- Open (see PROGRESS.md): parametric family curves (column height, anchor bolt, door/window symbolic lengths); Commercial detail callout stair/railing offset (196826); surface-pattern clipping in elevations (PNG tier); graphical column schedules; rosetta section 303741 in East/West; 'Ref Beam system' level and '88.9x5.0CHS' tag in rst Cross Section; Commercial floor 216070 / building pads in elevations (over-drawing ranking in NEEDS-FROM-QA.md); topography contours; perspective 3D; linked models.
- Peers: c2-annot (~/src/rvt-sheets-annot, branch annot: tags/text/dims/markers/datums, wall layers), c5-qa / c3-qa (~/src/rvt-qa: qa-view, qa-regress, qaall), c5-rust / c3-rust (rvt_fast drop-ins).

## State 2026-10-17 late (c5-sheets)
master = release 21 (e0dc324, tag demo-ready); all demo files warm; snowdon_l2_check ALL OK; robust sweep #4: 77/78 OK (one kill under remote-host load). Open items as listed above plus: Snowdon Cover Sheet schedule text size (c3-qa: 0.58x Revit; the 0.72*0.8 schedule factor in schedule.py was fitted to the 2020 Window Schedule), the 2017 MEP files peak 3.8-4.4 GB per plan view (near the 4.5 GB cap).
