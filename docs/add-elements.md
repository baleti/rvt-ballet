# Adding elements to an existing .rvt (experimental, tools only)

Status as of 2026-11-20. ADD is **not** part of the product edit/save path (`rvtballet/edit.py` whitelists set/move/rotate/delete/change-type ops only). The scripts in `tools/` write a NEW output file, never in place, and every output must be judged in an offline Revit VM before it is trusted.

## Clone ADD: `tools/rvt_add_clone.py SEED OUT --src ID [--dx --dy --dz] [--count N]`
Clones an existing childless FamilyInstance (new id = max+1, offset by dx/dy/dz), registers it in the Global/Latest id-lists that hold the source, adds an ElemTable row.
- VM-proven (open clean, untouched elements identical): Autodesk 2024 samples (HVAC, Plumbing), 2023 rst_basic, several counts (`--count 2/3` in one build). Chained ADD on an ADD output is refused (Revit drops the earlier element).
- Refused with nothing written: source with dependents (host walls, dimensions), source in no id-list, files with an unmatched partition layout, 2025 files (year gate), counts outside 1..50, damaged inputs.
- `--force` (disables the dependents/counter guards) also needs `RVT_ADD_FORCE_UNSAFE=1`; experiments on throwaway copies only.
- The clone inherits the source's parameters, including Mark (duplicate Marks appear; Revit only warns).

## Not possible as clone-and-patch
Hosted door/window: Revit rewrites the host wall record (cut-out geometry list, geometry generator ids), re-creates the companion FamilySymbol and re-points ids (compared on a Revit-made wall + window pair). Needs a decoded wall-cut writer; stays "not implemented".

## Other generators (level, grid, sheet, text note, column; Structural 2024 layout)
Replay Revit-made record sets; each refuses with a message when the file's registries do not match (`REFUSED: ...`).
