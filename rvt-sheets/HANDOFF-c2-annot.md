# HANDOFF c2-annot (2026-10-15)
Worktree ~/src/rvt-sheets-annot, branch annot (all work committed; dev has merged annot up to 'merge annot' c4ee6a6; last annot commit fd4048a is also in dev or mergeable without conflicts). Never edit ~/src/rvt-sheets-dev directly; c5-sheets owns dev and froze drawing code during the release (warm + smoke).

## Done (details in PROGRESS.md, section 2026-10-15 c2-annot)
- Text-note leaders (viewdraw.text_note_leaders), control API keys cat/paper/part/anchor (ViewDrawer._finish; CONTROL-API.md), hang flag for markers outside framing (RVTSHEETS_HANG=1 in tools/view_svg.py).
- Level heads in sections/elevations (datums.py): ends along the view right axis from the level origin, bubble = right end, free 0.0 = 3D end.

## Tools
out/annot/qa.sh FILE VID (render + qa-view text findings; HANG=1 to include marker texts), out/annot/dx.sh 2020/20_Residential_Sample_Project VID (DXF per-layer recall). remote-host: single views only (MemoryMax 2G); anything bigger via h1run.

## Open, in priority order
1. Stair path UP/DN: StairsPathElement (m_upText/m_downText, link m_stairsLinkElementId); Revit path = S-STRS-ANNO line along the run centre + 90 degree arrow, ends at the break line or run end; our stair break line is one tread above Revit's (basement stair: Revit break between treads 4/5, cut z -4). Data: DXF 156499, 32, 180203 of Residential.
2. Parts for tags/datums/markers/spots (CONTROL-API-ANSWERS.md TODO), element props table (name/type/params/hostId), gs on annotation prims.
3. Appliance labels REF./DW/W (not in the symbol records), property line labels (Commercial site 29237, Revit-computed placement), Commercial Mezzanine head in 1:8 wall section, '?' texts (A-ANNO-NOTE).
4. Not started: dimension alternate units/angular, revision clouds, keynotes, hatch patterns.

## Update 2026-10-16 (late)
All annot work is merged into dev up to 'keynote / grid-section clipping' (release 7 on master = 9a780e7 per c5-sheets, release 8 queued). Since the first handoff: stair paths + stair plan symbol, spot coordinates, tag leaders/labels/wrapping/system-family types, dimension text rounding + alternate units + hidden unresolved dims, text-note leaders/borders, grid bubble rules (N-S north end, E-W low end), level extents/heads/lines (Center dash-dot, mirrored left heads in details, annotation offsets), section marker clamp/clip, elevation markers outside crop, view SVG framing (all annotations, crop clipPath), Help Button regions/text, JoistSystem sketch hidden, keynote leaders, control API keys (cat, paper, part, anchor, gs, host, elements[eid] props).
Method that found most of it: side-by-side of our SVG/sheet with Revit's own PNGs in ~/rvt-research/gt_views/<file>/<id>.png (out/annot/sbs.sh FILEKEY VID, out/annot/shs.sh FILEKEY SHEETNO SHEETID) plus tools/compare_dxf.py MISS_LAYER / EXTRA_LAYER cluster listings. Always re-check the Snowdon L2 sheet (~/demo-state/dir/img/sheet_L2_revit_original.png) after datum/grid changes.
Open: section marker ends across views (data in PROGRESS.md), joist system notes (need a Revit export of Snowdon L2), Commercial area tag value (Area element not decoded), room fill stipple / counter hatches (surface patterns, c5-sheets), legend 'Calculating...' row, detail level-head side rule is inferred from 3 views.

Regression check for annotation work: tools/annot_regress.sh (10 golden views, ~6 min on remote-host single-view renders) vs tools/annot_regress.baseline.

Demo view guard: tools/snowdon_l2_check.py (run after any datum / plan-view change).

## STOPPED 2026-10-16 (orchestrator: claude2 needed by the user)
Worktree clean, everything committed on branch annot (last: tools/snowdon_l2_check.py + HANDOFF notes). c5-sheets merges annot into dev; unmerged at stop time: section/elevation marker clip at the crop (inset), family-lines-above-cut exemption for structural columns (URGENT: dev's 6b0188d hides all Snowdon L2 column symbols), snowdon_l2_check.py, annot_regress baseline. Next steps for whoever resumes: run tools/snowdon_l2_check.py and tools/annot_regress.sh after merging; open items listed above (section marker ends rule, joist system notes, Area element value, legend 'Calculating...' row, level-head side rule in details).
