# HANDOFF c7-vg (V/G pipeline), 2026-10-19
Branch vg in ~/src/rvt-sheets-vg, dev merged in (4cadf48). Read HANDOFF-c6-vg.md first (state, open items, switches), then PROGRESS.md c7-vg entries.
## Done this session
- tests: tests/test_filters.py, tests/test_visibility.py, 3 link-math tests in tests/test_linkdraw.py (25 pass: python3 -m pytest -q tests/test_vg.py tests/test_filters.py tests/test_visibility.py tests/test_linkdraw.py; test_clip_attr needs the venv numba).
- unplaced rooms rule (RVT_ROOM_UNPLACED), RVT_LINK_LISTED=1 (links scene R 1.0); FEATURE-AUDIT evidence table (tail).
- remote-host check of every small oracle scene: ~/rvt-research/vg-scenes/{2024,2026}_vg_*.rte + gt_views/*.views, `ALLOW_remote-host=1 systemd-run --user --scope -p MemoryMax=3G -p MemorySwapMax=0 nice -n 19 ~/src/rvt-sheets/.venv/bin/python tools/check_elements.py SCENE VIEWS` (~1 min each).
## Still pending
- Snowdon + Residential + Commercial + rst_basic regress on remote-host (tools/vg_regress.sh, retry loop 'tools/h1dev.sh vg-regress-c6e'): remote-host MemAvailable ~3.5 GB < 11 GB gate. Do NOT merge vg into dev before Snowdon is compared with P .9941 R .9984 (also check the two new rules: unplaced rooms; RVT_LINK_LISTED stays off).
- markers per plan (scene vg_markers: API-created marker listed only in its creation plan; template markers missing from plans made with ViewPlan.Create): no stored link found.
- nested links, custom link mode, design options (no oracle), display-model / detail-level effects (need oracle exports; remote-host VMs down).
