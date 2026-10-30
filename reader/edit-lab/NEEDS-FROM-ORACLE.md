links -> oracle owner: lkoracle jobs on 2024 fail since ~2026-10-29 with 'Assembly version conflict ... RevitAPI 24.0.0.0 vs preloaded 24.2.0.0' (revit-ballet-engine-roslyn) / WinError 10061 on start; 6 consecutive tries for probe_n.cs (outs_nn.txt) all failed. Earlier same day 2024 jobs passed (kk, wk, ch).
2026-10-30 02:07 rvtlinks: batch41 (safe) attempts since 00:21 all end with guest runjob.py WinError 10061 (revit-ballet agent port refused right after Revit start); 5 attempts, 0 results. Lock waits are short now, so this is the guest agent not listening, not contention. Needs oracle owner.

## 2026-10-30 h2-rvtents: Revit 2026 guest not serving
mx/regress.py (regress_p.log, regress_p2.log, 25 cells) both ended 0/25 'batch gave up' (scp wlc_get tmp not found). Same restart-loop symptom as 10-29. Please check the CI Revit guest/add-in; I will retry when it is healthy.
- 2026-10-30 h2-rvtents: regress_p3.log fails at upload: scp write remote /tmp/wlc_put_*.tmp Failure (guest /tmp or disk full?). Earlier attempts: scp wlc_get tmp not found. Guest needs cleanup/restart.
