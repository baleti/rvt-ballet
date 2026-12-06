# Viewer features missing for class B shortcuts (ranked by shortcuts unlocked)

Source: docs/revit-shortcuts-status.md (tools/gen_shortcut_status.py). 10 class B shortcuts remain (updated after queue items 8-15).

1. Snap kinds that need curve / sketch geometry: 10 shortcuts (SI SP SQ SR ST SX SZ S2 SG SW). The measure tool only knows triangle vertices and edges; these need edge-edge intersection, perpendicular foot, arc tangent/quadrant, midpoint between two picks, grid snapping.
2. Activate a viewport on a sheet: 2 (AV DV). The rvt-sheets page has no viewport concept; the feature belongs in the rvt-sheets repo.

Done in this branch: the two cheapest, highest-value pieces of the former "snap kinds" feature (SE end, SM mid, SN nearest, SC centre, SO none, SS all: six shortcuts, about 20 lines in app.js snapTo) and BX (section box around the selection, 14 lines, no app.js change besides two window exports).
Next best: halftone override (item 2), roughly 100 lines (texture bit + shader mix).

Also done since: ZS, 3W, 3F, TL (sheets page), EOH, VOH (ghost bit), EOD (tCol texture), VR (read-only), XS XL VF (selection filters in localStorage). Remaining B list: see docs/revit-shortcuts-status.md.
