# rvt-sheets handoff
**CURRENT: see HANDOFF-c4-sheets.md (written 2026-10-14 at the weekly-budget stop; resume Sun 2026-10-18 ~08:05). This file keeps older notes.**

Last good commit: `git log -1` (tag demo-ready = last smoke-tested commit). Demo: `~/src/rvt-viewer/bin/rvt-view FILE.rvt --sheets`
(or `./rvt-sheets serve FILE.rvt --port 8810` -> /sheets/#local). Prep: `./rvt-sheets warm FILE...` (then instant), `tools/smoke.sh FILE` = headless check.

## Done this session (details in PROGRESS.md)
warm command + READY.json + cache.json + cached badges/prefetch/keys/index/present + PDF export; cache key = file + drawing code (not reader);
robustness sweep: 78 corpus files, 7 left over the 3.5 GB cap (rme_advanced/basic big MEP files; 2.9 GB peak, fine under 4.5 GB on remote-host);
fidelity: room/door/window tags, keynotes, section markers (heads/labels/visibility rules), level extents, topo poche, material cut patterns,
filled regions + masking in detail families, elevation occlusion (depth buffer for family lines, wall bodies), schedules (values, order, groups),
room colour schemes, dimension unit formatting, compound wall layers (partial).

## Open / next (biggest first)
- (done) robustness sweep: 78/78 corpus files OK (PROGRESS.md table).
- Surface patterns in projection (roof shingles, wall brick/CMU face patterns), compound wall layers for stacked/curved walls, wall sweeps,
  view-range-dependent halftone/underlay, rebar (area/path reinforcement bar by bar), graphical column schedules, perspective 3D, dimension
  alternate units, revision clouds, spot elevations, linked models, design options.
- Image fidelity table (SSIM) not re-run since these fixes: tools/fid_images.py FILE EXPORTDIR OUTDIR (run on remote-host via h1run).
- Reader requests: NEEDS-FROM-READER.md item 3 (type built-in values in symbol_params).

## Notes (2026-10-14)
- remote-host job names are shared by all agents (unit h1-<name>): another agent's job stopped/overwrote mine twice (fid7, fid8). Use a unique prefix for
  rvt-sheets jobs, e.g. `h1run run sheets-fid1 ...`.
- Section markers in plans: rule = plan view range meets the section's vertical extent + plan crop meets the section line + scale rules
  (exact on Residential and Commercial, rst_basic 10 spurious, Snowdon lists its 6 sections in the single plan with unlimited depth only: unexplained).
- Shaded 3D views: rvtsheets/shaded3d.py (software renderer; 'perspective' views on sheets use crop tangents x 11.6 ft for the paper size: empirical).
