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
