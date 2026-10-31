# QUEUE h2-rvtents (edit/save test swarm), started 2026-10-30
Inherits all open items of QUEUE-rvtedit2.md (1,3,4,5,7,9,10,11,13-18,20,22-29). Order: offline-first (Revit VM is flaky), Revit cells batched.
Additional items (tick with date + number):
1. [x] (2026-10-30: 11 more files gate 11/11, content 11/11) noop rewrite sweep on all remaining sel50 files <30 MB (noop2.log), aggregate to SCOREBOARD.
2. [ ] Revit 2026 open of every noop output (batch via probe) : open + SaveAs + element count equal.
3. [x] (2026-10-30: 104 files incl. rerun, 104/104 gate+content) noop sweep with strict gate on manifest files <20 MB
4. [x] (2026-10-30: mutants_ole.py 12/13 refused, the 13th changes a v3-ignored header field) Mutant corpus 2: container mutants (truncation x4, magic, dir start, DIFAT, dir sector zero, dir entry dup, FAT chain zero, gzip trailer zero, partition random bytes)
5. [x] (2026-10-30: in-place save dst==src was unsafe, gate failure deleted the source; now sibling .part temp + gate + os.replace; tested success + forced-gate-fail source md5 unchanged, no leftovers; kill -9 mid-write tested: source md5 intact, orphan .part<pid> remains) Savegate overwrite semantics
6. [x] (2026-10-30: read-only dir: exit 1, PermissionError, source md5 intact, no temp; ENOSPC covered by same path, not simulated) Disk-full / read-only target: gate leaves source untouched, clear error.
7. [~] (2026-10-30 offline double+int on b0629 gate ok + reader readback; Revit readback pending) Parameter storage types edit matrix (string/int/double/id/bool) on 3 files, Revit read-back.
8. [ ] Rooms/MEP/annotation classes: pick one instance each, mv + asp, read-back.
9. [ ] Worksets: element keeps workset after cp/mv on workshared file.
10. [ ] Nested family instance edit (mv/del inside family doc files).
11. [~] (2026-10-31 anchor rule derived from real data; needs one Revit-made GT of adding Comments to an all-null-pointer element) asp coverage on 45 classes
12. [x] (2026-10-30: b0623 22 ok, b0629 22 ok, b0251 11 ok, b0003 13 ok; 0 gate failures) class_sweep on 4 more files
13. [ ] Revit read-back of params_b0629 and the 16 ok class cells once the guest is healthy.
14. [x] (2026-10-31: 100/100 byte-identical, gate 100/100) noop sweep fast+shortcut over all manifest files <20 MB
15. [x] (2026-10-31: 20 ops on 5 files, only owning streams change) Edit + shortcut: for 10 files apply mv/asp and assert every non-owning stream is byte-identical to the source, aggregate.
16. [x] (2026-10-31) Save-as to a new path while the source is open read-only / on a path with spaces and unicode: output opens, source unchanged.
17. [x] (2026-10-31) Two sequential saves in place (A then B on the same path): second source is the first output; gate against the ORIGINAL on request (chain gate).
18. [x] (2026-10-31) Concurrent writers: two rvtedit runs to the same dst, no torn file (temp+replace atomicity).
19. [~] (2026-10-31 table for 7-49 MB done; 100+ MB needs offload) Large-file edit timing table (b0652..b0710): load/save/gate seconds and RSS with the patches, for the demo budget.
20. [x] (2026-10-31 refuse exit 3) Lock file / read-only source attribute: refuse with a clear message; never chmod.
21. [x] (2026-10-31 id round trip 5/5 + byte-level: mv 20 B, rot 139 B changed of 425,908 in the owning partition)
22. [ ] Merge the verified fast patches once the writer has merged them: re-run regress and noop sweep on the merged tree.
23. [ ] Revit read-back of all 16+22 class cells and params_b0629 when the guest is healthy.
24. [ ] dele residue: classify the remaining id occurrences after a delete (own old copies in earlier partitions vs references in other elements), then compare with a Revit-made DeleteElements save (GT) when the guest is back; clear foreign references that Revit clears.
25. [ ] Revit check of dele on an element with records in several partitions (b0629 334397): element gone after open, count -1, no dialog; if the orphan older copy resurrects it or triggers repair, make dele also remove the older copies (all partitions) and re-test.
26. [~] (2026-10-31 found: ElementId lists of other records; owner element not yet resolved) Offline: classify the foreign references (b0629 Partitions/4 offsets 860, 35203) via the owning elements' field logs.
