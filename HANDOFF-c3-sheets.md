# HANDOFF c3-sheets (claude3, 2026-10-18)
## Trees / release routine (HOST RULES: remote-host = user's daily driver; everything beyond one tiny single-view check goes to remote-host via h1run)
- ~/src/rvt-sheets = DEMO tree (master, tag `demo-ready`). Other agents sometimes commit there directly: ALWAYS `git merge --ff-only dev` (never a plain merge: a conflicted merge once left the demo tree broken).
- ~/src/rvt-sheets-dev (branch dev) = integration. Peers' branches: annot (c3-annot, text/fonts/schedules), detail (c1-detail, details/titleblock/shaded 3D), vg (c3-vg, element lists / view graphics). `git merge BRANCH` into dev (PROGRESS.md conflicts: keep both sides, strip markers), syntax check, then:
  1. warm on remote-host: set a new log name in out/c5/warm_h1.sh, `nohup bash out/c5/warm_h1.sh > out/c5/warm_h1X.log &`, wait for `WARM_H1 finished rc=0` + `warmed 22 sheets, 149 views`. Do not edit rvtsheets/*.py while it runs (the cache pull needs the same key).
  2. `tools/h1dev.sh NAME bash tools/release_check.sh` (remote-host: cache completeness of the 5 demo files via tools/cache_check.py + snowdon_l2_check; ends 'RELEASE CHECK OK'); retries while remote-host < 11 GB; jobs killed by the shared 9 GB slice show as 'oom-kill' (rerun).
  3. one-file server smoke on remote-host (light): `SMOKE_SHEETS_ONLY=1 systemd-run --user --scope -p MemoryMax=1500M nice -n 19 tools/smoke.sh ~/rvt-research/corpus/2020/20_Residential_Sample_Project.rvt`.
  4. `cd ~/src/rvt-sheets && git merge --ff-only dev && git tag -f demo-ready`. Log a line in ~/demo-state/H1-QUEUE.md.
- remote-host python env has no aiohttp / no .venv / no chromium: no server smoke, no viewer there. remote-host files outside h1run's list (tools/*.sh, rvt-sheets) need tools/h1dev.sh (rsyncs dev) or a manual rsync.
- Last release: demo-ready = d44ec2b (dev head at that time). Robust sweep 78/78 OK (peak 3.8 GB, 2017 rme_advanced).
## Open (highest value first)
1. Cover sheet 206143 (Commercial): speckled stucco, revision table header separator, outer frame weight, white-vs-beige panels; sheet list first-row offset. Review pair + audit table: FEATURE-AUDIT.md (cover sheet section), ~/rvt-qa/AUDIT-206143.md.
2. Beam occlusion in coordination plans: Snowdon L2/L3 (581543/581553) need beams drawn under a slab, L4/L5 need them hidden: discriminator unknown (compromise RVT_OCC_BOT_TOL 0.2 ft in viewdraw: L2 R .86, L3 .70, L5 P .74). Notes in PROGRESS.md.
3. External 3D viewport images (viewer renders): mechanism done (compose.py vp3d/<file sha1>/<viewid>.png, tools/install_vp_png.py), not installed: viewer wall materials / sky not matching yet.
4. RadialDim not drawn (label format unverified); graphical column schedules; revision clouds; topography contours; parametric family curves.
5. Pending peer branch merges: see `git rev-list --count dev..annot|detail|vg`.
## Tools added this session
tools/release_check.sh, cache_check.py, probe_mesh.py, probe_tess.py, probe_color.py, vp_spec.py (viewer camera specs), install_vp_png.py; env knobs: RVT_SHEET_MIN_W, RVT_FRAME_OCC / RVT_OCC_BOT_TOL, RVT_ELEV_REBAR, RVT_SECTION_TOL, RVT_PAT_ORIGIN / RVT_PAT_ANCHOR, RVT_FONT_SUBST, RVT_TEXT3D_MESH, RVT_WALL_MESH (off), RVT_VP_PNG.
