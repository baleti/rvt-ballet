# HANDOFF c8-rvtedit (claude8 session, 2026-10-21)
Read PROGRESS.md tail, EDITING.md, ~/demo-state/SCOREBOARD.md (in-place editing section). edit-lab is git-excluded in the public $HOME repo; nothing committed or pushed.
## Done and verified in the offline Revit VMs (2024+2026, audit on)
regress.sh; hosted copy (window on wall); multi-partition Electrical 2026 cp+mv; new ops `as` (sheet), `av` (plan view), `pv` (viewport), chain av+as+pv in one save; ProjectInfo string + type double edits (rvtedit._modify_span for records spanning gzip members); rvt-sheets pdf renders the new sheet S900.
## Open
1. (FIXED 2026-10-22) rotation.
2. Site 2026 cp: last partition 101 is a 1479 B stub (no serialized dummy item); cp into 100 is invisible to Revit.
3. 2026 derived type strings (IfcGUID) not stored, not editable.
4. Facades 2024 cp of instances with children; wall opening cut after hosted add needs Revit regen.
5. Not started: rooms, dimensions, tag creation, views other than plan, viewports for existing views/sheets (pv supports only views/sheets created in the same run).
## Notes
Heavy jobs on remote-host (h1edit.sh); small scans on remote-host take ~12 s under systemd-run cap. Do not name scripts work/grp*.py (shadows stdlib grp). No background jobs left running.
## Update (claude6 session)
pv now supports existing views/sheets (PASS 2024+2026). Remaining open list above minus item 5's "viewports for existing views/sheets". Next: tag creation, rooms, dimensions, view scale/crop edits on existing views.
2026-10-22 added ops: crop, vt, upl, at, tn, delv, dels (all PASS in Revit VM, see PROGRESS.md tail); regress2.sh combines them. Open: rooms, dimensions, multi-line text notes, 2024 dels schedule orphan, items 1-4 of the list above.
2026-10-22 (later): rotation fixed + default, wall move (perpendicular only), demo.sh showcase, regress.sh PASS. Next candidates: run demo.sh's exact op set through the Revit oracle (one save), along-axis wall move, door/window opening cut after hosted add, rooms/dimensions, Site 2026 stub partition.
2026-10-22 (end of session part): new ops mvd (dimension line), asp on elements without string set (Mark/Comments aliases), mv on walls (perpendicular), rot exact; matrix2.py generality (8 files PASS); delete cascade study (del needs explicit ids except views/sheets); streams changed by an edit: ElemTable, Latest, 1 partition. Open: int/double param sets for elements lacking them, along-axis wall move, opening cut after hosted add, multi-partition view/sheet groups (Electrical 2026), Site 2026 stub partition, Facades 2024 cp with children, floor sketch-aware delete (`delf`), rooms (no corpus testbed).
## Final note (claude6 session end, 2026-10-22)
Nothing to commit: edit-lab is git-excluded in the public $HOME repo; all code is in rvtedit.py, notes in PROGRESS.md/EDITING.md, scoreboard updated. Verified in the Revit VM: crop, vt, upl, at, tn, mvd, delv, dels, delf, rot (fixed), mv wall (perpendicular), asp on elements without a set, pv/as/av on 8 files (matrix2.py), regress.sh and regress2.sh PASS. Unverified in Revit: `dele` (offline set matches Revit's on 36/39; 3 misses listed in PROGRESS.md). No background jobs running; no VM left up by me.
## Update (c8 session, 2026-10-22)
New ops, all PASS in Revit 2024+2026 audit on unless noted (details in PROGRESS.md tail): multi-partition view/sheet ops (auto partition pick), dele (wall+hosted), vtpl, vds, int (detail level), hide, ovr/ovx (colour/halftone/line weight/transparency per element in a view; empty ad-hoc list only), hidecat (V/G category off), regress3.sh (7 per-view ops one save). catovr (category override colour/weight/cut): decoder read-back exact, Revit run PENDING (VM lock held by rvt-extract rfacheck jobs; work/co26.sh retries and writes work/co_all.out; first attempt failed with 'no Revit port' = harness, not edit).
Renderer gaps reported in NEEDS-FROM-SHEETS.md: element overrides, hide, hidecat not applied by rvt-sheets render.
Open: fill pattern/colour overrides, ovr on views with existing overrides, door/window opening cut, Facades 2024 cp with children, int/double param sets for elements lacking them, rooms/dimension creation.
RESOLVED 2026-10-22 08:45: disk-full blocker fixed by moving the oracle overlay to remote-host ~/vm-overflow (symlinked), see PROGRESS.md.
