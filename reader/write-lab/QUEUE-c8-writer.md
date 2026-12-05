# QUEUE c8-writer (write-lab). Newest status at top of each item; tick when done.

1. [~] Wall cuts, isolated walls: 2026 geom3 DONE and fitted (rec 0 unexplained in all 4 directions, item 17-39 unexplained, files/openfit_geom3iso_2026.json); next: explain the remaining item doubles (position regime? try features x*L, positions beyond 75 ft), then 2024 (rosetta 220240 queued).
2. [ ] Wall cuts, joined walls: decode why the wall record grows (geom2: 4087..10905 B) = join/neighbour sections; diff one 4087 B and one 9146 B record.
3. [ ] Window instance record 571/573 B regimes: fit_inst on geom3 windows.
4. [ ] Wire fitted cuts into genlib2.make_wall_open (any direction, within the isolated-wall regime); new spec key; vcheck + full protocol 2024/2026.
5. [ ] Root cause of the Revit 2024 random kill (~50%): host disk was 98-100% full (qcow2 stalls); recheck kill rate with tools/mini_open.py (16 opens, jobq) now that disk has 42 GB free. If rate drops to ~0, record; else restart overlay VM with MEM=10G.
6. [ ] SCOREBOARD-h2.md: keep savegate rows (2024 full+colmove ok, 2026 example+colmove ok); add rows for wall move, wall delete, param edit through savegate (tools/matrix_rvt_edit.py with spec pairs from full_2024/2026).
7. [~] 2026 DONE PASS; 2024 audit-on pending (Revit 2024 guest open failure). Run protocol on specs/example_2024.json and example_2026.json (never Revit-tested); add to scenes/REGRESSION.md.
8. [ ] Free-size roofs: D>W landscape/portrait done; levels above L1 done; sloped/hip roofs rosetta.
9. [~] RAILING length DONE offline (railings[].length, 97 linear doubles); Revit 2026 protocol queued 220270; stairs and curtain walls are structural (not linear) -> stay shift objects.  (rosettas stair_len, railing_len, curtain_len defined + queued 220230_rosetta_len_{2024,2026}; then fit linear in length)  Stairs/railings/curtain walls writer (free shape): rosettas with 2 lengths each, fit linear in length.
10. [ ] Rooms on L1 / bounded by arbitrary walls without the finishing pass.
11. [x] DONE 2026-10-14 (LOG.md): blend needs top profile at its own z; sweep needs a vertical sketch plane, profile in XY at path start. 12 complex-geometry family rosettas for 2024+2026.
12. [ ] Tags by pure writer (type import + Latest delta).
13. [ ] Worksets / design options rosettas.
14. [ ] 2021-23, 2025 add-ins (Revit 2021 never exposed the agent port).
15. [ ] Oracle requests: check ~/rvt-research/NEEDS-FROM-ORACLE.md bottom each hour; answer c8-sheets/c8-geometry/rvtedit2.

## Added 2026-10-29 (user order: rvt-ballet open/edit/save/overwrite with zero corruption; Revit VM is the verifier)
16. [~] 2026 DONE 8/8; level/view/sheet add + rename type belong to rvtedit2 (in-place insertion; spec pairs shift ids of everything allocated later so they are not minimal diffs) (wall_move, param_mark, col, win, door, floor, text, dline; ledger generated/sg/ledger_2026.tsv); 2024 blocked by the Revit 2024 guest open failure; remaining classes: level add, view add, sheet add, rename type.  Save-gate Revit matrix, class by class (tools/matrix_rvt_edit.py pairs, open via open_test.py with api_stage retry): param edit, wall move, wall delete, column move (done 2024+2026), door add, window add, floor add, level add, view add, sheet add, text note, rename type. Record PASS/FAIL per row per year in SCOREBOARD-h2.md.
17. [~] (offline part DONE 2026-10-29: 10/10 scenes byte-identical through savegate save_as; Revit open of the originals = protocol PASS; overwrite variant + Revit reopen of outputs still open) Identity save: untouched copy of 10 delivered scenes through savegate save_as and overwrite; byte-identical output expected; Revit open ok each (2024 + 2026).
18. [x] DONE by savegate tests (39 passed 2026-10-29: kill -9 at every step, ENOSPC, readonly, conflict, journal recovery, 100 cycles): Overwrite safety: kill the save mid-write (journal recovery), concurrent-modification guard, readonly target, full disk (tmpfs) : original untouched in every case; document results.
19. [ ] Extreme files: 300 MB container (exp/huge_raw.py), 0 elements template, 200k-entity DWG-style stress is dwg side; RVT: tower20 (736 elements) save + open in both years.
20. [ ] All writable versions: 2024, 2026 verified; try 2020-2023, 2025 corpus files through savegate identity save and open in Revit 2026 (2020 opens via upgrade) : list which versions are safe.
21. [ ] Edit classes on a REAL corpus file copy (not writer scenes): single param edit, move, delete on Snowdon samples; open in 2024/2026 VM; pass matrix.
22. [ ] Revit open audit ON (Document.Open with audit) for every savegate output: no repair prompts; add audit step to matrix_rvt_edit.py --open.
23. [ ] Semantic diff: dump (jobs/geomdump) of source vs edited file in Revit: only the declared element differs (element count, ids, parameters).
24. [ ] Revit 2024 kill-rate: rerun tools/mini_open.py 16 opens now that the host disk has 42 GB free; if still ~50% restart overlay VM with MEM=10G and compare.
25. [x] CANCELLED: savegate already has its own ledger format (savegate/evidence.py RVT_ROWS: identity, unicode_long_path, cycles100, edit_wall_move, edit_param_mark, edit_col, edit_win, edit_door, edit_floor, edit_text, edit_dline) and runners tools/matrix_rvt.py + matrix_rvt_edit.py (owned by the savegate agent). My JSON generator was redundant and was removed. My job: keep the Revit side reliable (api_stage retries 5x, vmlock FIFO, disk) and run any row the owner asks via NEEDS-FROM-ORACLE.

## Orchestrator order 2026-10-29 (Revit VMs as the main gate)
26. [ ] BLOCKED on remote-host: the memory files named in the order (project_revit_vm_small_profile_decision.md, feedback_revit_new_task_fresh_qxl_vm.md, revit_vm_split_ci_blank_password.md, project_revit_remote_dsl_2026_10_10.md) and the tools `revit-remote` / `rdp-windows-vm` / ci.sh do not exist on remote-host (they live on remote-host). Until copied here, the only gate I can drive is the existing overlay CI guest (CID 30, campaign/guest.py, vm.lock FIFO). Ask the orchestrator to copy those files (or run the small-QXL-VM setup on remote-host) before I start a second VM.
27. [ ] Ledger: every row opened in the CI guest is appended (aggregate) to SCOREBOARD-h2.md; failures to a list with minimal repro (FAILURES-c8-writer.md): today's list = [Revit 2024 random kill ~50%/open (repro: tools/mini_open.py, same bytes pass and fail), no content failure found].
28. [ ] Run savegate overwrite cycles (100x) with a Revit open every 10th cycle, both years, and an element-count + edited-parameter read-back through the add-in (jobs/geomdump or a small read job).
