# HANDOFF c1-detail (claude1, stopped at 91% weekly, 2026-10-17)
Worktree ~/src/rvt-sheets-detail, branch `detail` (from dev ae2de3b). Commits: 1d01b7b (detail/section fidelity), NEEDS-FROM-READER entry, 7edba15 (drafting-view draw order, stipple dot), 0b149ca (PROGRESS sweep). c3-sheets was asked (tmux) to merge; NOT confirmed. Not warmed, no smoke on this branch (viewdraw/schedule/patterns are in the cache key: needs warm + release routine). No uncommitted work.
## Done (see PROGRESS.md tail for numbers)
surface hatch cut at section plane; column location line skipped in details; open wall cut chains polygonized (detail scale<=24); wall wins over floor/footing/pad/topo in sections; model-pattern lines at cut weight; schedule outline/medium line styles; drafting views apply draw order (masks); DXF P/R sweep of 42 views in PROGRESS.
## In progress: Cover sheet 206143 titleblock audit (user task)
Tools: scratchpad render_sheet.sh (SHEET=206143, server on venv of ~/src/rvt-sheets + PYTHONPATH tree), crops via Revit PNG ~/review-compare/2020_Commercial/206143_Cover_Sheet_sheet__revit.png (3000 px wide; titleblock crop x .835-.97 w). Revit sheet DXF has NO titleblock entities: PNG is the only reference.
Measured differences (crop px at 3000 px sheet width, Revit vs ours):
- 'www.autodesk.com/revit' centred in Revit (x 149-283) vs ours right (228-360): note is halign=2 at origin x 3.007 in cell 2.968..3.385: wrong alignment mapping (should centre in cell).
- Consultant blocks: ours 8% taller (line spacing/size), y +2 px.
- 'Pharmacy' label 10 px lower in ours (label valign bottom handling: Revit baseline sits a descent above origin); 'A - 00' 10-12 px lower in ours (bottom of glyph 1955 vs 1945, overlaps the rule); 'Owner'/'Cover Sheet' ok (+-2 px).
- Field labels (Project Number/Date/Drawn By/Checked By/Scale) are top-aligned small text in Revit, ours 2-7 px lower.
- Rules: Revit has rows at y 1778,1805,1832,1859,1885,1957,1983; ours lacks the rule at 1832 (between Date and Drawn By) in the detection and the rule at 1957 (above Scale row); ours has H lines at y(ft) .3761,.3449,.3136,.2824,.2511,.1678,.1365 so check which are missing/hidden by white masks and why the 1957 rule (y~.1365/.1678) is not drawn full width.
- Interior thin lines look light grey in ours only through anti-aliasing at pen 1 (0.076 mm, black); Revit PNG rasterises hairlines 1 px black. Consider a minimum display width for sheet hairlines (decision for user/c3-sheets).
- Not yet audited: rotated date/time stamp at right edge, revision table header text, schedule line weights (sheet list, How Do I), help icons, viewport titles/bubbles, 3D viewports (realistic render, sky), site plan fills (owners c3-sheets/c3-viewer/c3-geometry).
Code: rvtsheets/sheet.py titleblock(), _note_prim(), _halign/_valign (flag-bit hypotheses 0x80 centre/0x100 right, 0x800 bottom: calibrate against the measurements above), svg.py text_svg.
## Other open
Weak DXF views: 228085, 196766, 1253612, 8176/8157/8237, 173631, 236726 (wall edges seen through window opening). Stone/rubble fills, Residential/rst detail pass not done. Reader asks in NEEDS-FROM-READER.md (door schedule sizes, wall/floor join, open wall solids).
