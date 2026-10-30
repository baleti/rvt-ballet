# rvtedit2 failure list (aggregate, minimal repros; sources are local studyx/Autodesk files, ids only)
Open:
- F1 b0630 new sheet (`as:2356:S900:MatrixSheet`, Revit 2026): file opens, sheet S900 count 0. Probe queued (probe_b0630.log). Suspect: sheet template/cascade lives in another partition (dup-record class).
- F2 pre-2024 (4-byte ids) insertion: b0292 (2022) cp default path to be re-verified after TRIP_GLOBAL restriction (probe_b0292c.log).
- F3 b0278 (2022): UNEDITED control crashes Revit 2026; b0023 (2019) and b0200 (2020) crash Revit 2024 unedited: unusable as beds.
- F4 Revit 2024 guest kills Revit shortly after start at random (writer analysis); 2026 used as oracle meanwhile.
Fixed (regress.py guards): member split on insert (CorruptModel), per-partition ElemTable episode, duplicate-record shadowing (rename/vds/crop), crop partition choice, rot without header bbox, 4-byte ids in cascade/makers.
Not our bug: Revit's own MoveElement throws on b0614 beam 22239 (huge bbox); b0292 inst 1918046 dy>=2 crash.

## G1 (fixed 2026-10-30) selfcheck gate scanned only the first 67 of 528 gzip members of a partition
rvtw.members() stops at the first inter-member frame that is not 32 bytes. selfcheck now scans for members like wlpart. Random single-bit flips in a saved b0629 output (mutants.py, 30 trials): accepted 18/30 before, 4/30 after. Remaining accepted flips sit inside a member but leave the inflated bytes and CRC valid (deflate padding) or in frame bytes: content-neutral.

## F5 (fixed 2026-10-30) mv + rot + asp on one record lost the element in Revit
b0615 title block 179438: any two of mv/rot/asp fine, all three: record truncated 559 -> 409 bytes, instOrigin z garbage, Revit drops the instance (elements 4316 -> 4307). Root cause: rotate used g.replace_existing(rec=whole record) keyed at record end, the same key as the deferred record editor (mv/asp), both rewriting the record from the original bytes. rotate now emits same-length byte spans through _rec_edit; overlapping spans are overlaid (_merge_spans). Offline: 128 trace entries, z 0.0, strict gate ok; single rot byte-identical to before. Revit 2026 re-verified: 5-op prefix 4316, all 11 ops 4323, instance found.

## F6 (open, 2026-10-30) pre-2024 rot has no effect in Revit (b0292, 2022)
mx pre24a: rot_inst on b0292 inst 1771026 opens clean but Revit reports dRot 0.0 deg and origin unchanged (2019 b0005 rot PASS). The record-only rotation (no header Outline.m_minmax path) is not what Revit reads for 2022; next: GT with Revit's own RotateElement on 2022 (gt_move3 pattern, GT_VM=2026) and diff item/record.
## F2 update (open): pre-2024 cp default path, b0292 (2022): opens, but "added 43 elements, expected 1, no added element is a copy" with many removed ids: copy not loaded as an element (INS_MERGE and 8-byte triple rules do not apply to 4-byte-id files). Needs the same GT diff as 2024 (gt_copy.py on a 2022 file).

## F2 characterisation (2026-10-30, open): 2022 cp on multi-partition files is read and silently dropped by Revit 2026
b0251 (2022, partitions 182+183, 28-byte ElemTable rows [id][id][a][b][c][0][-1]): default cp opens clean, but the new id is absent (E(newid)==null, FamilyInstance count identical to raw, no instance at +6 ft); the Revit-2026 upgrade's own graphics style that normally sits on that id is gone too, so Revit does read the new ElemTable row and then discards the element. Tried in Revit: triple variants (global max default, TRIP=tmpl, TRIPADD=1, TRIP=same), target partition 182 and 183, TRIP_GLOBAL: all dropped; INS_MERGE=0: CorruptModel (so in-place merge is right). Works: 2019 single-partition b0005 (PASS-W). Open hypotheses: DocumentIncrementTable/History (7 KB / 15 KB here vs 141/130 B in the 2019 file) need an episode entry for the new element; 2020-22 header variant (no bbox) needs different template header. Next: rows' episode vs DocumentIncrementTable content, and b0192 (2020, 1 partition) cp as a second single-partition check.

## F7 (fixed 2026-10-30) text note on 2020 file made Revit drop the owner view and its notes
b0192 (2020): tn gave 4296 elements (raw 4304), TextNote count 2 -> 0. Bisect SKIP_HDRADD=1: 4305, 3 notes. Cause: genlib2.hdr_list_add defaults to 8-byte ids and rvtedit called it without the id width (owner-view deletion list rewritten wrongly on 4-byte-id files). Fix: pass self.g.W. Revit 2026: 4305 elements, 3 notes incl. MXNOTE. Also: new_sheet on b0192 PASS-W (S900 n=1), mx UNSUPPORTED gate for pre-2024 new-element ops removed (stale).

## F2 update 2 (2026-10-30, open): all 4-byte-id insertions into multi-partition files fail
pre24d (Revit 2026): text note and new sheet on b0257 (22 partitions): text CorruptModel, sheet S900 absent; b0292 (20 partitions): text and sheet absent. Single-partition 2019/2020 files pass (b0005 cp, b0192 sheet; b0192 text after F7). TRIP_PART=1 (per-partition most common triple, 4-byte ids) on b0251 cp: still not loaded (instances 5975 = raw); TRIPADD with it overflows (most common triple contains 0xffffffff). So the ElemTable triple is not the cause. Next suspects: DocumentIncrementTable/History episode entry, PartitionTable, header region of the target partition (first member descriptor / counts), A-link chain across members in a 65 MB partition.
