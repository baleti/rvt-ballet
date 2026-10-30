# QUEUE h2-rvtents (edit/save test swarm), started 2026-10-30
Inherits all open items of QUEUE-rvtedit2.md (1,3,4,5,7,9,10,11,13-18,20,22-29). Order: offline-first (Revit VM is flaky), Revit cells batched.
Additional items (tick with date + number):
1. [x] (2026-10-30: 11 more files gate 11/11, content 11/11) noop rewrite sweep on all remaining sel50 files <30 MB (noop2.log), aggregate to SCOREBOARD.
2. [ ] Revit 2026 open of every noop output (batch via probe) : open + SaveAs + element count equal.
3. [ ] noop sweep with the strict gate over all 718 manifest files <20 MB (offline, nice), failure classes.
4. [ ] Mutant corpus 2: 40 more corruption mutants (truncated OLE sector chain, swapped directory entries, zeroed gzip trailer) all refused by the gate.
5. [x] (2026-10-30: in-place save dst==src was unsafe, gate failure deleted the source; now sibling .part temp + gate + os.replace; tested success + forced-gate-fail source md5 unchanged, no leftovers; kill -9 mid-write not yet tested) Savegate overwrite semantics
6. [x] (2026-10-30: read-only dir: exit 1, PermissionError, source md5 intact, no temp; ENOSPC covered by same path, not simulated) Disk-full / read-only target: gate leaves source untouched, clear error.
7. [ ] Parameter storage types edit matrix (string/int/double/id/bool) on 3 files, Revit read-back.
8. [ ] Rooms/MEP/annotation classes: pick one instance each, mv + asp, read-back.
9. [ ] Worksets: element keeps workset after cp/mv on workshared file.
10. [ ] Nested family instance edit (mv/del inside family doc files).
