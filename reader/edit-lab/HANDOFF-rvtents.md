# HANDOFF h2-rvtents (2026-10-31, updated late)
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

## Added since (all offline, committed; see PROGRESS.md for numbers)
- rvtedit hardening: refuses non-finite / >1e6 ft numeric args (exit 4), op text > 4096 chars, read-only targets (exit 3); UTF-16 unit length prefix (_u16, emoji bug); several mv on one element summed; several mv/rot on one element run as sequential layered passes (RVTEDIT_NOLAYER=1 disables); atomic save.
- Gate: selfcheck chunked inflate + source-scan reuse; duplicates already in the source tolerated. DECLARED-EDIT READ-BACK (rvtedit._verify_declared): asp, rl, rv, av, as, mv (m_instOrigin), rot (m_RefDir), vds, tn text, cp offset, crop re-read from the OUTPUT file; mismatch => GATE FAIL, output removed. mx/test_declared.py, mx/compose_check.py.
- Tools: mx/{fuzz_chain,class_sweep,edge_values,elem_equal,find_tpl,param_find,timing,noop_sweep NOOP_FAST=1,untouched UNT_FAST=1,mp_cp MPCP_FAST=1}.py; patches/run_fast.py (fast inflate + unchanged payload keeps the original stream bytes; patches the CURRENT write-lab/wlpart.py text) : NOT merged into write-lab yet (asked in NEEDS-FROM-ORACLE.md).
- Numbers: noop 100/100 byte-identical (<20 MB files, fast), 43 MB noop 13 s (was 165 s); fuzz 105+30 chains, 0 failures; class sweeps 5 files 548 attempts 0 gate failures.
- LESSON: trace(eid) returns the OLDEST record; for multi-partition files set PART=<latest_partition> (os.environ) before reading, or read-backs look at a stale record.
## Still blocked: Revit guest add-in down since 10-30 ~10:00 (confirmed through the official queue). First thing to run when it is back: python3 mx/regress.py --vm 2026 --only asp_,av_,params_ (asp never read back from Revit), then the full suite (29 cases).
