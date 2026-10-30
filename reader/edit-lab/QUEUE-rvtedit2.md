# QUEUE rvtedit2 (edit matrix + edit-lab), written 2026-10-29
Goal: every .rvt written by rvt-ballet / rvtedit opens in Revit (2024, 2026) without repair, untouched content identical, edit visible as intended.
Oracle now: Revit 2026 (MX_VM=2026 / PROBE_VM=2026, 2024 files upgrade on open); Revit 2024 guest is intermittently killed. Work top to bottom; tick with date + measured result.
NB: the plan file ~/demo-state/PLAN-viewers-editors.md named by the orchestrator does not exist; derived from PROGRESS.md.

1. [ ] Finish sweep s2 (groups 2,3) and publish the aggregate in SCOREBOARD (cells run / PASS / PASS-W / FAIL by class).
2. [x] (2026-10-29: Revit's own MoveElement throws on that beam; discovery now skips absurd-extent instances) mv-origin0: b0614 inst 22239 (origin 0,0,0, identity Trf, geometry in project coords): offline +1,+1 but Revit bbox moves 3,2. Revit-made MoveElement ground truth (mx/gt_move2.py pattern), diff item/record, fix _shifted.
3. [ ] Pre-2024 insertion default path: re-run b0292 (2022) cp with CLI defaults (expect element +1) and add text/sheet/clone on a 2022 and a 2019 file; classify.
4. [ ] Pre-2024 untouched-content check: control vs edited fingerprint diff for mv/rot/dele/asp on 6 files of 2019/2020/2022/2023 (PASS-W budget).
5. [ ] Zero-edit rewrite (noop save) of 30 studyx files across years: open + SaveAs + fingerprint identical to the original (corruption baseline for the save path).
6. [~] (2026-10-29: b0629 + b0623 done, 11 ops: each touches only the owning partition (+ElemTable/Latest for insert/delete); extend to the 35 files) Byte-level guarantee: for every edit op, assert that all partitions/streams not touched by the op are byte-identical to the source (offline test over the 35 offsweep files).
7. [ ] Edit chains: edit-save-reopen x5 (mv, rot, cp, asp, dele in sequence) on 8 files, Revit 2026 open after every step.
8. [x] (2026-10-30: b0615 11 ops in one save open in Revit 2026, elements 4323 = 4316+5 sheet+2 notes, title block kept, view/level rename, vds, crop, sheet, notes read back; found and fixed F5 mv+rot+asp truncation) Multi-edit single save: 20 mixed ops in one rvtedit call (move/rotate/copy/delete/param/rename/crop/vds/text/sheet) on 5 files; Revit open + readback of all.
9. [x] (2026-10-30: b0623 P0,P1,P3,P4 and b0628 P0,P1,P3,P4,P6 all load in Revit 2026, elements +1, instance at +6 ft; b0630 offline gate ok; b0643/b0645 no usable instance; only 6 local 2024 files <=40 MB are multi-partition) Insert into every partition of the other multi-partition 2024 files (not only b0623): pick 6, cp into each partition, Revit 2026 loads the copy (elements +1).
10. [~] (2026-10-29: offline only: b0710 151 MB Editor load alone 367 s / 1.2 GB RSS (the 1336 s included my 3000-id search), one trace 1.2 s, b0702 edit+gate 1425 s; load dominates, profile it; /usr/bin/time missing, use resource.getrusage; Revit open pending) Large files: cp/text/sheet on the 3 biggest 2024 studyx files (>100 MB), memory (RSS) and time numbers, Revit open.
11. [ ] Workshared / central / detached models: cp, move, param edit on 4 workshared 2024 files; check worksets (element keeps its workset) and that Revit opens detached.
12. [x] (2026-10-29: b0615 delete section/plan/text/instance: all 4 open in Revit 2026, element counts 4316 -> 4307/4308/4315/4307, no dialog) Delete cascade: dele of hosted instances, walls with inserts, groups, views with viewports, sheets; Revit open + no orphan errors.
13. [x] (2026-10-30: dele group/member, mv/cp member, new mvg/cpg group ops all PASS in Revit 2026 on b0630) Group edits: move/copy/delete a group instance and a member of a group; Revit read-back.
14. [ ] Type edits: change type (instance -> other symbol), type parameter edit, rename type, duplicate type; Revit read-back.
15. [ ] Create elements from scratch in an existing file: wall, floor, column, door in wall (hosted add), room, grid, level: one probe each on 2 files; Revit open + collector count (reuse add_wall, extend).
16. [ ] Views/sheets/viewports: place_view (needs a plan-view template viewport), schedule instance, tag, dimension create; fix the SKIP classes of s2 (place_view/hide/ovx = SKIP on tiny files, find files that have targets).
17. [ ] Phases, design options, worksets, filters, view templates: one read-modify op each; Revit read-back.
18. [ ] Purge / delete unused types, upgrade/save-as across years: our file opened in 2026 and re-saved; reader (our own) must still read it identically to the source.
19. [x] (2026-10-29: mx/regress.py, REGRESS 13/13 PASS on Revit 2026) Regression suite: turn the verified minimal repros (b0623 cp into P0/P1/P3/P4, b0615 sheet/text/clone, b0629 mv/rot/cp, b0623 view 312 rename/vds/crop, b0292 cp) into one script `mx/regress.py` runnable in one Revit session (probe), aggregate pass count to SCOREBOARD.
20. [ ] Retry policy in vmbatch: re-verify FAIL-OPEN CorruptModel cells once in a fresh batch (b0615 new_sheet flake: identical bytes opened fine twice) and report flake rate.
21. [x] (2026-10-29: selfcheck.py + RVTEDIT_GATE=1|strict in rvtedit; passes mv/cp/dele on b0629, refuses SKIPET cp (exit 2, output removed), catches a 1-bit flip inside a gzip member; TODO wire into rvt-ballet save path + more corruption mutants) Save-gate for rvt-ballet: before overwrite, run the edit, then offline self-check (reader re-read of the output: element count, ids unique, ElemTable rows = records, chain walks) and refuse to write on failure; add tests that mutate the output to prove the gate refuses.
22. [ ] Revit 2024 comparison once the guest is stable: re-run the s2 groups on the 2024 oracle and diff results against 2026 (expect upgrade artifacts to vanish).
23. [ ] Profile the slow loader on 100+ MB files (b0710 load 1336 s): cProfile, find the quadratic step, fix, re-time.
24. [ ] Wire selfcheck gate into the rvt-ballet save path (needs its location from orchestrator).
25. [x] (2026-10-30: bit flips 26/30 refused (4 content-neutral), structural ElemTable mutants 4/4 refused strict) Add 10 corruption mutants (inter-member frame bytes, ElemTable row dup, header truncation) to the gate tests.
26. [ ] F6: pre-2024 rot no effect (b0292 2022): Revit-made RotateElement ground truth on 2022, diff, fix.
27. [ ] F2: 2022 cp not loaded as element: gt_copy on a 2022 file, apply the 4-byte-id insertion rules.
28. [ ] Text/sheet for pre-2024: find template elements (text note, sheet) in older files so the ops are no longer UNSUPPORTED.
29. [ ] F2: test 2022 cp hypotheses: DocumentIncrementTable/History episode entry for the new element; cp on single-partition 2020/2022 files (b0192).
30. [ ] F2: byte-diff a single-partition 4-byte insertion that Revit loads (b0192 text) against a multi-partition one (b0251 cp): list every stream/structure that differs in kind (PartitionTable, DocumentIncrementTable, partition header counts), then test each.
31. [x] (2026-10-30) F8: group move carries members; group copy duplicates members and lists them in the new group (Revit CopyElement/MoveElement ground truth on b0630 group 825343).
