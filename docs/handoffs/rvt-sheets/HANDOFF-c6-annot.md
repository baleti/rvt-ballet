# HANDOFF c6-annot (2026-10-19, claude6)
Worktree ~/src/rvt-sheets-annot, branch annot (dev merged at e008fee; all work committed, ask c6-sheets to merge). Details: end of PROGRESS.md + CONTROL-API.md 'Update 2026-10-19'.
Tools: tools/pdf_text_all.py (Revit per-view PDF word diff), pdf_text_regress.sh (+ pdf_text.baseline, 159 views; run on remote-host), text_pairs.py, bst_dump.py, h1_text.sh. qa-view needs RVTSHEETS_DIR=~/src/rvt-sheets-annot.
Running: retry loop (tools/h1_text.sh via h1run, name annot16) in background on remote-host, fires when remote-host has 11 GB; kill it with `pkill -f q16.sh` from a shell NOT matching that name.
Open: dim values of dims with moved references, link dims in Snowdon L1_43_High / Parking, area tag values, section marker ends in plans, RCP section marker visibility (view_l 2614), 'CL' nested symbol text, 3D datum text outside crop.
