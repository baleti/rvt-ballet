# HANDOFF c4-rvtedit (account claude4) -> claude7, 2026-10-19
Role: IN-PLACE EDITING of real .rvt projects without Revit (user goal: read, write, edit, view). Dir ~/rvt-research/edit-lab (git-excluded; $HOME is a PUBLIC repo; corpus proprietary: never commit/publish; no vendor SDK; no em dashes; no pushes). Hard rules from the original brief: demo must not break (tags demo-ready), never contact officeA/officeB, no rm with globs, remote-host light only.
READ FIRST: EDITING.md (ops, rules), PROGRESS.md (pass matrix + oracle queue), NEXT.md (priorities), memory project_rvt_edit_lab.md.
## Tools
- rvtedit.py SRC DST op...   (ops in EDITING.md: str, rl, rv, fld, dbl, asp, vpo, mva, mv, cp, aw, rot, del, deps); env YEAR, PART, SRCPART, NOREG, TRIP, BREP, AABB_BELOW, HDR/REC/ITEM_SKIP. rvtgen_e.py = write-lab rvtgen + skips.
- oracle.py YEAR FILE TAG body.cs [--audit] [--keep]  (offline Revit VM on remote-host via write-lab/campaign/guest.py, shared vm.lock)
- h1edit.sh YEAR SRC DST ops  (runs rvtedit on remote-host via h1run with retry until the 11 GB gate opens; pulls DST back)
- matrix.py, regress.sh, selftest.sh (offline, no VM, uses 5 MB Construction template + vcheck), builds.sh, nextbatch*.sh
## State
- Verified in Revit (2024+2026, audit on/off): string param edit/add, level/sheet/view rename, view scale, viewport move, TextNote and tag move, FamilyInstance move/copy (childless, last partition in multi-partition files), delete wall + 7 dependents, add wall (any angle/type/width/height; volumes exact), combined saves. Details/numbers: PROGRESS.md.
- Key rules: insert new header/record/zone item at index 1 (HDR/REC/ITEM_SKIP=1, default in Edit.save); new elements into the LAST partition (CLI auto); Latest registry only lists with >=2 ids; edits queued; several edits of one record merged (_rec_edit); Gen.locate false 21-byte zone matches filtered.
- UNVERIFIED after refactor: move now edits the record via _rec_edit (re-run regress.sh / t6 move on VM).
## Blockers at handover
- remote-host has NO VMs (oracle unavailable) since the reboot; user must restore (QXL VMs).
- remote-host h1run gate (11 GB) closed by the background VM (known, user informed); do not touch VMs or the gate.
- A background chain builds.sh may still be waiting (remote-host builds: work/mp56.rvt, work/t40.rvt, work/fac3*.rvt); restart with `bash builds.sh &` if gone. Queue noted in ~/demo-state/H1-QUEUE.md.
## Next steps (priority)
1. When VMs return: run the oracle queue in PROGRESS.md (items 1-7): multi-partition end-to-end (nextbatch6.sh run()), rotation BREP=2 (rb_rotg.cs, rb_sol.cs; target volume 46.333, x -71.366..-68.634), Facades 2024 copy skip variants (rb_f.cs), HVAC Mark edit, hosted copy (cp:589763), regress.sh after the _rec_edit refactor, matrix.py reruns (54/56/58/59 2026; 44/45/47 2024).
2. Rotation: rotate only face-frame [point,vec,vec] blocks (see PROGRESS rotation analysis).
3. Open classes: doors/windows (hosted + opening cut), rooms, dimensions, tags creation, new views/sheets/viewports (port write-lab templates, insert in last partition), values for elements without parameter set objects, other Revit years.
4. Report to the user only milestones with numbers; coordinate via files (NEEDS-FROM-*.md); reader gap note already in ../NEEDS-FROM-READER.md (added wall decodes approx/None).
