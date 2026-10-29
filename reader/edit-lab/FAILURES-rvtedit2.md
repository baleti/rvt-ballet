# rvtedit2 failure list (aggregate, minimal repros; sources are local studyx/Autodesk files, ids only)
Open:
- F1 b0630 new sheet (`as:2356:S900:MatrixSheet`, Revit 2026): file opens, sheet S900 count 0. Probe queued (probe_b0630.log). Suspect: sheet template/cascade lives in another partition (dup-record class).
- F2 pre-2024 (4-byte ids) insertion: b0292 (2022) cp default path to be re-verified after TRIP_GLOBAL restriction (probe_b0292c.log).
- F3 b0278 (2022): UNEDITED control crashes Revit 2026; b0023 (2019) and b0200 (2020) crash Revit 2024 unedited: unusable as beds.
- F4 Revit 2024 guest kills Revit shortly after start at random (writer analysis); 2026 used as oracle meanwhile.
Fixed (regress.py guards): member split on insert (CorruptModel), per-partition ElemTable episode, duplicate-record shadowing (rename/vds/crop), crop partition choice, rot without header bbox, 4-byte ids in cascade/makers.
Not our bug: Revit's own MoveElement throws on b0614 beam 22239 (huge bbox); b0292 inst 1918046 dy>=2 crash.
