# HANDOFF c3-vg (V/G override pipeline), 2026-10-18
Branch `vg` in ~/src/rvt-sheets-vg (c3-sheets merges into dev; merge dev into vg often). Read VG-PIPELINE.md, PROGRESS.md (c3-vg entries), FEATURE-AUDIT.md (measured section at the end).
## What exists
- rvtsheets/vg/: template.py (TPLCTL), groups.py, resolve.py (resolve_view = per-element override stack + sources; compact_view = styles table / cat_style / overridden elements / fill_patterns / materials), links.py (link display settings, per instance), api.py; route GET /sheets/api/{mid}/view/{id}/vg.json[?full=1] (server.py + drawings.vg_text); CONTROL-API.md section 'Graphics resolution'. tests/test_vg.py (5 unit tests).
- visibility.py element-list rules (all with RVT_* env knobs): design options, perpendicular + in-crop datums, 3D grids/levels (2022+), view meta elements (ExtentElem, active section boxes), rooms across the cut, ceiling-plan volume, walls above cut, scope boxes, dimension reference rules, worksets (rvt_worksets), Structural-discipline wall significance. decode.py: view['design_options'], ['workset_vis'], filter 'enabled' (m_bEnabledFlag: FIXED, was never read).
- filters.py: Type Name / Family Name fall back to the element's type params (a general type fallback hid 2300 Snowdon joists: do not widen it).
## Measured (remote-host, tools/vg_regress.sh through tools/h1dev.sh; element lists vs Revit)
Snowdon 2024/2026 P .9941 R .9984; Residential P .949 R .990; Commercial P .968 R .995; rst_basic P .986 R .988.
Oracle scenes (~/rvt-research/vg-scenes, gt_views/2024_vg_*; tools/vg_scene_check.py): filter order = stored order, filters merge per member (verified on Revit PNG), phase status 213/213 + phase presentation overrides match PNG, hidden/isolate sets, discipline (Structural walls rule), worksets (recall 1.0), links (HLE 1 = by linked view). Everything except elevation markers matches.
## Open
1. Elevation markers: Revit lists none in API-created plans (all scene views + rosetta VR plan), all in the 8 seed plans; request for MARKERVIS rows pending in NEEDS-FROM-ORACLE.md (c3-writer). 8 extra FP per scene view.
2. CoordinateSystemDisplayElem listing rule unknown (1 element per view).
3. Residential view 36 (ceiling plan) still lists wall sweeps / floors / stair runs below its cut although the ceiling volume starts at the cut: debug with tools/vol_probe.py (was running).
4. Link CONTENT not drawn (needs multi-file loading; link targets of Snowdon are in the corpus); custom link mode unverified.
5. Hidden-line semantics for transparency etc. (c3-viewer): compare with Revit 3D PNGs.
## Rules of the road
remote-host only for multi-view/file jobs: tools/h1dev.sh NAME bash -c '$HOME/rvt-env/bin/python tools/X.py $HOME/rvt-research/...' (retries while remote-host is busy; unique NAME per job; scene files need rsync to remote-host rvt-research/vg-scenes + gt_views/2024_vg_*). Never touch master/dev trees.
