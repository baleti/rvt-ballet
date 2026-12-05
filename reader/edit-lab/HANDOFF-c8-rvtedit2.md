# HANDOFF rvtedit2 (claude8, stopped 2026-10-26 on account cap)
Goal: .rvt edited by our tools opens in Revit with no corruption, edit visible as intended, untouched content unchanged. Matrix = file x op x year.
## Tooling (edit-lab/mx, all committed in the local ~/rvt-research git)
- mx.py RUNID --files b0xxx,.. [--corpus cNN=path] [--ops a,b] [--batch 12] [--phase CEVA]: C control (Revit VM open+discovery+fingerprint) -> E offline edit (rvtedit.py) -> V verify (one Revit session, audit open, readback, SaveAs) -> A fingerprint-diff analysis. Results ~/office-collection/rvtedit2/runs/RUNID/. Manifest ~/office-collection/rvtedit2/manifest.tsv (LOCAL ONLY), sel50.txt = 35 stratified files.
- summ.py RUNID: op x year table from plans.json+verify.json (no fingerprints). sweep_run.py RUNID groups..: E,V,A in small size groups, deletes edited .rvt per group (disk). probe.py SRC 'name[@SRC]|ENV=v|ops'..: variants in one Revit session. offsweep.py: Revit-free robustness sweep. gt_*.py: Revit-made ground truth (text note, move).
- vmbatch.py: batch runner (incremental guest log, copy-verify, warm-up, retry, no-port retry). NOTE: the CI Revit dies on the first open after start (fresh_warm idles); campaign/vm.lock is unfair and shared (rfacheck/lkoracle starve waiters for hours).
## Results so far (details in PROGRESS.md and ~/demo-state/SCOREBOARD.md)
- t3 (3 studyx + Autodesk Structural 2024, 15 ops): 26/28 PASS. Sweep s1 (Revit 2024, interim): 2024 files rename level 11/11, rename view 9/9, comment 5/5, delete 5/5, dim move 3/3; weak: new sheet, text note, crop/vds on tiny library files, cp.
- FIXED this session: ElemTable row stride (28 B pre-2024), 4-byte-id makers/cascade/dependents/string sets, wlpart insert after last member and edits straddling members, non-stub partition choice, add_sheet group by cascade, rot overflow/outline-less error, move/rotate shift only origin+outline corners (matches Revit's MoveElement byte for byte; b0623 mv and rot OPEN in Revit).
## OPEN failure classes
1. New-element insertion corrupts some 2024 files (b0615 text/sheet/clone, b0623 cp, b0646 cp): CorruptModelException (CArchiveException 105). Not hdr_add/registry/ET/skip knobs/TRIPADD. Latest probe queued but not run: b0623 cp into each partition (PART=Partitions/N,PARTSET=1; partitions 0,1,3(instance),4,5 stub).
2. Pre-2024 (ids 4 bytes) edits only offline-verified except rename/crop/vds on 2019/2020; 2019 b0023/b0098 and 2020 b0200 crash Revit even unedited; big 2022 files time out. 2022 move crash on b0292 inst 1918046 is inherent (Revit's own MoveElement dy>=2 crashes).
3. pv place_view: template viewport must be a plan view (disc.cs fixed); view/sheet edits silently dropped on tiny files (b0623/8/9: new sheet n=0, text n=0, crop inactive).
4. rot on 2020/2022 headers without outline (clean NotImplementedError).
## Host state
- Revit CI VM (qemu ci-20261011-194452, CID 30) pauses with io-error when host / is full: QMP socket /tmp/qmp-ci-20261011-194452.sock, send qmp_capabilities then cont. Host / has had < 1 GB free repeatedly (other agents' caches).
- Background jobs I left queued on the VM lock (may still run): probe b0623 cp partitions; sweep_run s1 (groups 8-10 of 9: b0206,b0255 / b0267,b0292 / b0346,b0401); rerun the mv/rot/cp cells of s1 for 2024 files after the anchor fix.
