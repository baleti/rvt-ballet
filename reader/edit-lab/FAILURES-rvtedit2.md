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
