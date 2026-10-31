# HANDOFF h2-rvtents (2026-10-31)
Role: RVT edit/save test swarm (edit-lab + write-lab on remote-host). Queue: QUEUE-rvtents.md (+ open items of QUEUE-rvtedit2.md). Log: PROGRESS.md. Scoreboard lines in ~/demo-state/SCOREBOARD.md.
## Done (measured, offline unless said)
- Atomic save: rvtedit writes dst.part<pid>, gate on it, os.replace on gate ok (before: dst==src + gate failure DELETED the source). Tested ok / forced gate fail / read-only dir / kill -9 (source intact, orphan .part left).
- No-op rewrite sweep (mx/noop_sweep.py, strict gate): 116 distinct local files 2005-2024, gate ok all, partition content identical all. Revit 2026 open of 6 no-op outputs (regress) ok; b0593 (2023) crashes Revit even unedited (file problem).
- Gate mutants: mutants_struct 4/4, mutants_ole 12/13 (13th = v3-ignored header field), mutants.py bit flips 26/30 (4 content-neutral).
- Gate false positive fixed: source with pre-existing duplicate ElemTable ids (b0652: 4).
- Class sweep (mx/class_sweep.py): 5 files, 548 move/add-string-param attempts, 84 ok, 464 clean refusals, 0 gate failures. asp refuses on classes with all-null pointer block (needs Revit GT to support).
- PERF: gzip member inflate was quadratic. patches/{rvtw_fast_members,wlpart_fast,run_fast}.py: b0652 load 50.6 s -> 2.5 s, byte-identical edit outputs; selfcheck chunked + reuses source scan: full no-op 165 s -> 68 s. Patches NOT yet merged into write-lab (writer's files; asked in NEEDS-FROM-ORACLE.md). ecc._encode_bits is the next cost (30 s).
## Blocked
- Revit 2026 guest not serving since 10-30 (regress 0/26 five times: batch gave up, scp tmp errors, upload write failure). Reported in NEEDS-FROM-ORACLE.md. mx/regress.py has 26 cases incl. params_b0629 (dbl/int read-back), noop x6, group move/copy, change_type (added by peers). Re-run it when the guest is healthy: python3 mx/regress.py --vm 2026 (stdout buffered until end).
## Gotchas
- pkill -f / pgrep -f patterns match your own shell command line: use PIDs. nohup jobs die with the tool shell: use setsid. Host load ~35: keep jobs niced/capped. h1run is not installed here.
- b0229 etc: see PROGRESS.md.
## Next
Revit read-back of params + 16 class cells; mp_cp b0659 (mpcp3.log); asp for all-null pointer classes (needs GT); pre-2024 insertion/rotation items from QUEUE-rvtedit2.md (3,26-29); worksets/groups/type edits.
