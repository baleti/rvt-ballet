# HANDOFF c4-sheets (new claude4 session, stopped 2026-10-15 at 96% weekly)

## Trees (unchanged rule)
- ~/src/rvt-sheets = DEMO tree (master, caches warm for the OLD drawing code). Do NOT edit there. demo-ready tag not moved.
- ~/src/rvt-sheets-dev = dev worktree (branch dev). All work below is committed there, nothing merged to master.

## Done this session (dev, committed; details in PROGRESS.md)
- 2D family region boundary edges drawn regardless of edge bit 0 (invisible-lines styles skipped); repeating details (GArray) walked;
  view-owned detail masks hide model ink without stored draw order; compare_dxf applies masks. Commercial Typ. Parapet 196813 DXF 0.59/0.67 -> 0.71/0.87.
- Compound layers of cut floors/roofs (like walls): Commercial canopy 195606 0.70/0.44 -> 0.77/0.66.
- Spot elevations drawn (draft, no Revit reference; Snowdon Structural has 315), Snowdon 2024 tags (m_taggedEntitiesCell) + Type Name from symbol chain
  (beam/column tags now W14x109, CB24x24 instead of empty boxes).
- remote-host sheets-dxf3 (before the floor/roof layers): Commercial sections 0.83/0.80, Residential sections 0.80/0.82, plans unchanged. rst_basic (local, out/rst):
  plans 0.72/0.84, sections 0.79/0.84; the gap there is rebar bar by bar (see below).

## Running on remote-host (check: ~/.local/share/offload/h1run status | grep sheets)
- sheets-robust1 (robust sweep of 78 corpus files, dev code from before this session's later commits): 44/78 done, all clean.
  Result file remote-host:~/src/rvt-sheets-dev/out/robust1/robust.jsonl (resumable: rerun `tools/h1dev.sh sheets-robust1 tools/robust_all.sh ~/src/rvt-sheets-dev/out/robust1/robust.jsonl`).
- sheets-fid10 (tools/fid_all.sh: image SSIM + DXF vs Revit for 2020 Residential/Commercial) -> remote-host:~/src/rvt-sheets-dev/out/fid10 ; pull with rsync -a remote-host:src/rvt-sheets-dev/out/fid10 out/.
- Neither affects the demo tree. No local jobs running (remote-host is loaded: sweeps only on remote-host).

## Requests out
- NEEDS-FROM-ORACLE.md 2026-10-15 (c4-sheets): Revit PNG+DXF exports of Snowdon Structural 2024/2026, Facades, Technical_school, Arch_Link (linked models), plus marker/spot/keynote dumps.
  c4-writer nudged. When gt_views/<year>_<file>/index.tsv exists: tools/fid_images.py FILE EXPORTDIR OUT on remote-host; tools/dxf_table.sh needs tools/views/<year>_<file>.jsonl (made from index.tsv, see rst_basic).

## Next
1. When robust1 is clean (78/78): merge dev -> master in ~/src/rvt-sheets, `./rvt-sheets warm --remote-host <4 demo files>` (Residential, Commercial, Snowdon 2024 Structural, 2026 Facades/template), tools/smoke.sh each, `git tag -f demo-ready`. The new tags/spot elevations change Snowdon Structural drawings, so it must be re-warmed.
2. Open fidelity items: area/path reinforcement bar by bar (RebarSystem m_layers: spacing, m_numberOfLines, direction/face; saved GLine of RebarInSystem is NOT a bar; gt_rebar RBC rows are ground truth; only rst files, not demo-critical);
   Commercial 196826 wall layer lines + column symbolic lines shown although Revit hides them; Residential door head 237863 (0.49/0.51); section markers in Snowdon (heads without section line, unverified);
   2026 Facades architectural elevation/section render takes ~70-80 s each locally (1700 solids): profile on remote-host and warm.
3. Linked models (Snowdon Structural has 6 RvtLinkInstance) and revision clouds (none exist in the corpus samples) are not drawn.

## Addendum (claude4 ending)
- No user bugs A-D were assigned to c4-sheets in my context (none received).
- Working state: dev branch clean and committed (last: HANDOFF-c4-sheets). Untested-by-smoke: dev has NOT been smoke-tested with tools/smoke.sh; do that before any merge to master.
- Successor c5-sheets: start with `h1run status | grep sheets`, pull out/robust1 and out/fid10 from remote-host, then follow "Next" above.
- Update at stop: sheets-fid10 FAILED on remote-host (check ~/offload/sheets-fid10.log and out/fid10/*.log; rerun via tools/h1dev.sh sheets-fid10 tools/fid_all.sh ...). robust1 at 60/78 and still running.
