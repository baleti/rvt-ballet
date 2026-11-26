# In-place save: what was tested (Autodesk samples, private copies, temporary gate files)

Method: every run used a private copy of an Autodesk Snowdon Towers HVAC sample (2024, 2025 or 2026) and a per-run gate file (`SAVEGATE_GATE`), so the real overwrite gate stayed closed. Verdicts come from (a) the editor's own verification, (b) an independent record diff (`rvt-ballet diff --all-records --ops`), (c) `rvt-ballet check` (the save gate's damage detector) and (d) opening the result in the offline Revit VM with an API readback. Each result is a single file.

| Hazard | Result |
|---|---|
| success path | saved, backup byte-identical to the original, no temp files |
| 3 chained in-place saves | every previous version recoverable; final file = exactly the 3 edits; opens in Revit |
| edits to two elements in one save | both land exactly in Revit |
| kill -9 during verify (4 moments), at the commit line (2) and 20 ms after (1), plus 16 timed kills | target is either the untouched original or a complete file; the 3 commit-window files open in Revit 2024 and read back the edit |
| external change during the save (append, byte flip) | refused as conflict, the external change survives; mtime-only touch saves |
| two simultaneous saves of one file | one wins, one refused (locked); no mixed file |
| stale / foreign lock files | live holder and other host refused; dead pid and old foreign lock taken over |
| damaged source (byte flip, truncation, zeroed blocks, header flip) | refused, file untouched (tests/test_inplace_damaged.py) |
| out of space at backup write / at rename | refused, original intact (tests/test_inplace_enospc_e2e.py) |
| read-only file / read-only directory | refused, untouched |
| symlink / hard link | symlink: real file saved, link kept; hard link: other names keep old content and a warning says so |
| odd path characters, 225-251 character names | saved, backup name shortened to fit |
| gate absent / wrong year / invalid JSON / empty / env switch off | refused (fails closed) |
| output path hazards for SAVE AS (same file, existing, symlink, hard link) | refused |
| restore of the oldest backup | original bytes; a damaged backup is refused |

Known limits: single files and one sample family; the Revit result concerns one element; power loss without fsync, network file systems, worksharing and groups are not covered; 2025 in-place stays gated in production.

Real Revit failures found (not corruption): `--set-num` on Space load parameters is accepted as verified but Revit ignores the stored value (dashboard FAIL x2). A move with a vertical component and moves of structural columns are refused by the editor's own verification.

## Update 2026-11-26 (command-line edit and savegate, synthetic 2026/2024 scenes and Autodesk samples, offline)
In-place SAVE! stays OFF by default (RVTBALLET_ALLOW_OVERWRITE, gate file). What was measured since, all with private copies and a temporary gate file (SAVEGATE_GATE):
- Interrupted saves: SIGTERM at 11 moments and SIGKILL at 14 moments of a save-as, SIGKILL at 23 moments of an in-place save (edit phase, verify, commit boundary, after the finish): the target was always either the untouched original or the complete new file (byte-identical to an uninterrupted run), never a partial one. A killed in-place save can leave a temp file and a lock file next to the original; the next save sweeps them and is not blocked (a lock from another host blocks for at most 6 hours).
- Concurrency: two in-place saves of one file: one wins, the other is refused as locked, result byte-identical to the solo run. Two save-as runs to one output: the one without --overwrite-output no longer replaces the other's file (fixed: the destination was re-checked only at the start). Two edits of one input to different outputs do not interfere.
- Outside changes: a same-size outside replacement within the same kernel timestamp tick used to go unseen by the post-backup check (about 10 percent of runs of the timing test); files modified in the last 3 s are now hashed. The record cache of the Python reader is keyed on mtime_ns, inode and ctime_ns (it served stale records after a same-size replacement in the same second).
- Backups and restore: every in-place save made its backup; restore(0) returns the exact bytes of the previous version and is reversible; a bad restore index is a clean error.
- Damage detection: one flipped bit in the middle, first and last byte of every stream (container streams of Autodesk HVAC 2024/2025/2026, Construction templates 2021/2022, synthetic scenes 2024/2026): 0 accepted by the gate (tools/rvt_stream_flip_gate.py).
- What an edit writes: move, rotate and set_string change exactly their declared fields (tests/test_edit_field_footprint.py); chains of three saved edits equal one combined edit byte for byte; no-op edits (zero move, 360 degree rotation, same value) are refused and write nothing.
- Revit VM (offline, strict twin comparison): move, rotate, move+rotate, chained edits, hosted window and door moves, Mark edits including CJK/umlauts, empty, padded, newline and 300 character values: open clean, readback exact, only the allowed element differs. FOUND and fixed: a type change of a wall-hosted window left the host wall's Volume/Area stale (the Revit-made twin changes them); change_type now refuses hosted instances.
- Not proven: Revit 2020-2023 through the command line (refused), 2025 for several ops, a type change of an unhosted instance (no sample with two free types), moves of beams/curtain walls/tags (no unpinned sample), power loss in the middle of the final rename (covered only by the crash-injection tests).
