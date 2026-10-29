# QUEUE c8-writer (write-lab). Newest status at top of each item; tick when done.

1. [ ] Wall cuts, isolated walls: rosettas walls_open_geom3 (2024, 2026) queued (jobq 220200_*); then fit_open_geom3.py with SRC += geom3, per direction, extended features (L*H, hp*H, direction sign); target: rec/item unexplained < 5 per direction.
2. [ ] Wall cuts, joined walls: decode why the wall record grows (geom2: 4087..10905 B) = join/neighbour sections; diff one 4087 B and one 9146 B record.
3. [ ] Window instance record 571/573 B regimes: fit_inst on geom3 windows.
4. [ ] Wire fitted cuts into genlib2.make_wall_open (any direction, within the isolated-wall regime); new spec key; vcheck + full protocol 2024/2026.
5. [ ] Root cause of the Revit 2024 random kill (~50%): host disk was 98-100% full (qcow2 stalls); recheck kill rate with tools/mini_open.py (16 opens, jobq) now that disk has 42 GB free. If rate drops to ~0, record; else restart overlay VM with MEM=10G.
6. [ ] SCOREBOARD-h2.md: keep savegate rows (2024 full+colmove ok, 2026 example+colmove ok); add rows for wall move, wall delete, param edit through savegate (tools/matrix_rvt_edit.py with spec pairs from full_2024/2026).
7. [ ] Run protocol on specs/example_2024.json and example_2026.json (never Revit-tested); add to scenes/REGRESSION.md.
8. [ ] Free-size roofs: D>W landscape/portrait done; levels above L1 done; sloped/hip roofs rosetta.
9. [ ] Stairs/railings/curtain walls writer (free shape): rosettas with 2 lengths each, fit linear in length.
10. [ ] Rooms on L1 / bounded by arbitrary walls without the finishing pass.
11. [ ] Blend/sweep family rosettas (Revit API rejects: find why).
12. [ ] Tags by pure writer (type import + Latest delta).
13. [ ] Worksets / design options rosettas.
14. [ ] 2021-23, 2025 add-ins (Revit 2021 never exposed the agent port).
15. [ ] Oracle requests: check ~/rvt-research/NEEDS-FROM-ORACLE.md bottom each hour; answer c8-sheets/c8-geometry/rvtedit2.
