# HANDOFF c2-sheets (2026-10-15, session-limit stop at 50%)

## Trees
- ~/src/rvt-sheets = DEMO tree, branch master. Drawing code = ea09cb7 (cache key code e8db1a447664) + serving-only changes (stale-cache
  fallback, docs). Smoke OK (Residential, Commercial, 2026 template). All 4 demo files open fully cached: Residential/Commercial/template current,
  Snowdon 2024 Structural + 2026 Facades via the new stale fallback (cache.json stale: true). demo-ready tag NOT moved (still f4c2a10).
- ~/src/rvt-sheets-dev = DEV worktree, branch dev: all fidelity work of 2026-10-15 (PROGRESS.md). Develop only here.

## Running
- remote-host job h1-sheets-robust1 (dev code): tools/robust_all.sh -> remote-host:~/src/rvt-sheets-dev/out/robust1/robust.jsonl (78 corpus files,
  resumable; ~1-2 h). Check: `ssh remote-host 'grep -c . ~/src/rvt-sheets-dev/out/robust1/robust.jsonl; grep error ~/src/rvt-sheets-dev/out/robust1/robust.jsonl'`.
  Pull: `rsync -a remote-host:src/rvt-sheets-dev/out/robust1 ~/src/rvt-sheets-dev/out/`.

## Next
1. When robust1 is clean: release dev -> master (in ~/src/rvt-sheets: `git merge dev`), warm on remote-host
   (`./rvt-sheets warm --remote-host <4 demo files>`), tools/smoke.sh each, `git tag -f demo-ready`.
2. Commercial Typ. Parapet 196813: detail items (break lines, brick, deck: e.g. 222982, 225884) walk to 6-10 curves with drawable style
   (Detail Items, gs 18455) but only their masking fill reaches the drawing: find where the curves are dropped in viewdraw (curves loop) or
   hidden (section depth test `_w` of symbolic lines?), then re-measure (DXF A-DETL-GENF 0.65, A-DETL-MEDM 0.28).
3. Residential typ. door head 237863 (door cut in section), '<Beyond>' rule in plans (attempt reverted), sheets SSIM re-run (fid_all on remote-host).
4. Open oracle question: NEEDS-FROM-ORACLE 2026-10-15 (doors/windows missing in Revit exports of the writer test file).

## Commands
- remote-host jobs from dev: `tools/h1dev.sh NAME CMD...` (rsyncs the dev tree; h1run alone syncs only ~/src/rvt-sheets). Max 2 jobs, sweeps only on remote-host.
- DXF tables: `tools/dxf_all.sh OUTDIR` (remote-host), single view: `tools/compare_dxf.py FILE VID REVIT.dxf --register` (sections use exact
  view-plane coordinates), overlay: `W=2400 tools/dxf_overlay.py FILE VID REVIT.dxf OUT.png [layer]`.
