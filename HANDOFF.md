# rvt-sheets handoff (c4-sheets, 2026-10-13)
Last good commit: `git log -1` (tag demo-ready = last smoke-tested commit). Demo: `~/src/rvt-viewer/bin/rvt-view FILE.rvt --sheets`
(or `./rvt-sheets serve FILE.rvt --port 8810` -> /sheets/#local). Prep: `./rvt-sheets warm FILE...` (then instant), `tools/smoke.sh FILE` = headless check.

## Done this session (details in PROGRESS.md)
warm command + READY.json + cache.json + cached badges/prefetch/keys/index/present + PDF export; cache key = file + drawing code (not reader);
robustness sweep: 78 corpus files, 7 left over the 3.5 GB cap (rme_advanced/basic big MEP files; 2.9 GB peak, fine under 4.5 GB on remote-host);
fidelity: room/door/window tags, keynotes, section markers (heads/labels/visibility rules), level extents, topo poche, material cut patterns,
filled regions + masking in detail families, elevation occlusion (depth buffer for family lines, wall bodies), schedules (values, order, groups),
room colour schemes, dimension unit formatting, compound wall layers (partial).

## Open / next (biggest first)
- 7 big MEP files exceed the 3.5 GB sweep cap: re-run tools/robust_all.sh on remote-host with the cap raised (edit MemoryMax in tools/robust_all.sh to 4500M).
- Surface patterns in projection (roof shingles, wall brick/CMU face patterns), compound wall layers for stacked/curved walls, wall sweeps,
  view-range-dependent halftone/underlay, rebar (area/path reinforcement bar by bar), graphical column schedules, perspective 3D, dimension
  alternate units, revision clouds, spot elevations, linked models, design options.
- Image fidelity table (SSIM) not re-run since these fixes: tools/fid_images.py FILE EXPORTDIR OUTDIR (run on remote-host via h1run).
- Reader requests: NEEDS-FROM-READER.md item 3 (type built-in values in symbol_params).
