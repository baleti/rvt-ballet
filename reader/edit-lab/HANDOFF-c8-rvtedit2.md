# HANDOFF rvtedit2 (claude8, 2026-10-25)
Goal: edited .rvt open in Revit without recovery, edit visible as intended, untouched content unchanged. Matrix = file x op x year.
## Tooling (edit-lab/mx, committed)
- mx.py RUNID --files b0xxx,.. [--corpus cNN=path] [--ops a,b] [--batch 12] [--phase CEVA]: C control (open source in Revit VM, discover targets via disc.cs, Revit delete sets, fingerprint, resave) -> E offline edit (rvtedit.py, 3G cap) -> V verify (one Revit session, audit open, readback, fingerprint, SaveAs) -> A analyse (fingerprint diff vs expectation). Results ~/studyx-tests/rvtedit2/runs/RUNID/results.jsonl. Manifest ~/studyx-tests/rvtedit2/manifest.tsv (LOCAL ONLY), sel50.txt = 35 stratified files.
- probe.py SRC 'name|ENV=v|ops'..: variants of one edit in one Revit session (bisect knobs: MV_SKIP=hri, SKIP_HDRADD, NOREG, SKIPET).
- ops.py registry (add ops here). vmbatch.py: batch runner, incremental guest log, retry, warm-up.
## Lessons
- Host is remote-host itself. vm.lock is non-fair, shared with lkoracle/rfacheck: expect long waits; batch many cells per turn.
- CI Revit dies on the first doc open right after start (looks like a crash, not edit related): fresh_warm idles 45 s + hello first; a cell is blamed only after 2 deaths. runjob has a hard 300 s window per job (budget 110 s per job, DEFER).
- Fixed: add_sheet assumed 6 consecutive ids (scattered in real files) -> cascade-based _sheet_group; rl/rv names with spaces (url-encoded now); rvtedit auto-picks PART for existing-element ops.
## Open failure classes (first t3 results, b0615 studyx 2024)
- tn (text note) and as (new sheet) -> CorruptModelException/CArchiveException 105 (probe pending: header add / registry / element table bisect).
- Cannot yet judge del_inst vs Revit delete set (disc.cs delset added, untested).
## Next
sweep s1 (35 studyx files, 15 ops), then fix by frequency; add ops: wall create, level/grid create, param types, groups, worksets, links, edit chains, 2025/2026 VM.
