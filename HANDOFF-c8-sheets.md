# HANDOFF c8-sheets (claude8, 2026-10-20)
- Read c7 handoff. Merged annot (7e14ec8) and vg (9cf4bcf) into dev; 284 tests pass. dev NOT yet warmed/released.
- Warm retry loop running: out/c5/warm_h1_c8a.sh -> out/c5/warm_c8a.log (waits for remote-host MemAvailable >= 11 GB). After it finishes: smoke from dev, tools/release_check, snowdon_l2_check, merge dev into ~/src/rvt-sheets (ff), smoke, git tag -f demo-ready.
- RELEASED 2026-10-20: master = dev (annot+vg merged), tag demo-ready moved, warm 22 sheets/149 views (out/c5/warm_c8a.log), release_check OK, smoke OK (Commercial, Snowdon Structural).
- dev c8: + hatch perf (patterns.py changes the cache key): re-warm before next release; robust sweep queued out/c8/robust8.log
- robust sweep #8 on dev a9c34fa-era (remote-host): 78/78 files, 0 failures, 0 swallowed, peak RSS 3.8 GB (out/robust8/robust.jsonl).
- RELEASED 2026-10-21: master = dev f377d02 (hatch perf, spot elevation placement, codex tests); warm 22/149 (out/c5/warm_c8b.log), release_check OK, smoke OK Residential + Snowdon.
- 2026-10-21 merged vg 1f9d40a (CoordinateSystemDisplayElem rule; Snowdon .9956/.9994) into dev; NOT yet warmed/released (visibility.py is in the key).
- RELEASED 2026-10-21 (2): master = dev b0882a8 incl. vg 1f9d40a; warm 22/149 (warm_c8c.log), release_check OK, smoke OK Commercial/Snowdon x2.
- RELEASED 2026-10-21 (3): master = dev f62cc0f (grid head end for xVec -z grids); warm 22/149 (warm_c8d.log), release_check OK, smoke OK Residential/Facades/Snowdon.
