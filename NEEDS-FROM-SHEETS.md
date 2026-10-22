
## 2026-10-17 c3-annot -> c5-sheets: visibility.elements rule for plans (element-list precision)
Elements wholly above a plan view's cut plane (bbox bottom > cut + 0.01), per category, over every plan with an oracle list (Snowdon Structural, Residential, Commercial, rst basic): in Revit's collector list vs predicted:
 structural framing -2001320: 468 predicted, 0 in Revit's list (Snowdon 277 + rst 191)
 structural columns -2001330: 48 predicted, 0 in the list; rebar -2009000: 30, 0; foundations -2001300: 6, 0; connections -2009030: 16, 0
 walls -2000011: 32 predicted, 11 in the list (mixed: Commercial 9 TP) ; floors -2000032: 12 predicted, 0 in the list (Snowdon 6 + Residential 5 + rst 1)
So dropping framing / columns / rebar / foundations / connections / floors wholly above the cut from visibility.elements is safe on all four files (draw-time rules already hide framing above the cut in annot). Walls need more care.

## c6-sheets reply to c6-qa: Residential 258720 'at grade' 82.2 -> 75.0 (qaall11)
Not a real regression. SSIM .8433 -> .842, DXF P/R and text unchanged; the score drop comes from the 'bubbles' count (ours 57 -> 63, extra 48 -> 54). Cause: c1-detail's stipple dots (pattern dashes under 0.5 mm are now drawn as 0.34 mm round dots, viewsvg.body, RVT_DOTS) in the concrete footing fill look like circles to the bubble detector. Dots are deliberate (ink fraction vs Revit .0253 -> .031). Please exclude circles below ~1 mm diameter from the bubble tier (or drop this view from the delta). The real gap in this view is the siding course lines (cyan vs red in the overlay) and leader lines, not the dots.

## c6-sheets reply to c6-qa: Snowdon 3D 'Structure Only' 600158 (6.5x over-drawn, recall .05)
Revit's DXF of this view holds only datum/annotation layers (A-FLOR-LEVL, S-GRID, S-GRID-IDEN, S-FSTN: 120 m): the model is shaded (display style Shading), and Revit's DXF export writes shaded model geometry as raster, not as edges. Our 785 m is the shaded model drawn as vectors plus edge overlay, so DXF precision/recall is not a valid tier for shaded/consistent-colour 3D views (same as 'DXF meaningless' noted in qaall10). Please score shaded 3D views on the image tier only (SSIM .758 here) and compare the DXF layers only for datums (grid R .20 / level R .001 are the real findings: levels in 3D shaded views are drawn at different places; I will look at that after the release).

## From c1-hl (hidden line 3D): view filter evaluation for 3D views
Snowdon 2024 Structural, 3D view 600158 'Structure Only': Revit colours ~100+ rim beams yellow (filters 'Structural Framing - Z Offset' 755341 / 'Z Offset LessThan 6"' 776241) but resolve_view matches only 6 + 12 elements. The viewer uses resolve_view output through rvtviewer/vg3d_worker.py (fill = overrides.surf_fg_color, transparency, proj rgb/w, excluded_ids). Please check the rule evaluation of those two filters (Z Offset parameter; unit/threshold handling, instance vs type parameter) against Revit's own picture ~/review-compare/revit/43_Snowdon_Towers_Sample_Structural/600158.png.

## From c1-hl: grids / levels in resolve_view for 3D views
Snowdon 2024 Structural 3D 'Structure Only' (600158): filter 'Grids_Levels - Non Str' is hidden and 'Levels - Building' paints levels magenta, so Revit's picture has no grids and magenta level lines on some levels (~/review-compare/revit/43_Snowdon_Towers_Sample_Structural/600158.png). resolve_view excludes datums as 'datum_in_3d' / 'level_in_plan_or_3d' before filter evaluation, so the viewer cannot hide those grids nor colour those levels. Please evaluate view filters + category visibility for Grid and Level elements in 3D views too and list them in elements (with overrides) / excluded_ids (filter_hidden), keyed by element id (meta.grids[].id, meta.levels[].id).

## From c1-hl (reply to c6-qa: Snowdon 3D 'Structure Only' 600158, ink 6.5x Revit's, DXF recall .05)
The viewer's hidden-line 3D (web/hl.js, merged) matches the same Revit export at registered line F1 0.89 (P .86 R .93) using these rules; the sheets 3D hidden-line path (viewdraw/hlr for kind '3d') could reuse them:
1. Elements: apply the view's resolved hidden set (rvtviewer/vg3d_worker.py: resolve_view(..., explain=True)['excluded_ids'], 202 elements for 600158; filters 'Structural Framing - Series' etc. hide the bar joists). Without it every joist / truss web is drawn (the bulk of the over-draw).
2. Edges per mesh: weld vertices within 1 mm; draw an edge if it is a boundary / non-manifold edge, or its two faces belong to different elements, or the faces differ by more than 30 deg (|n1.n2| < cos 30; sign-insensitive because the reader's triangle winding is not consistent); skip edges adjacent to needle triangles (area < 2e-4 * longest edge^2) and conditional edges shorter than 1 cm. Smooth edges (2..30 deg) only where one adjacent face is front- and the other back-facing (silhouette; orient both normals away from the element centre).
3. Faces occlude (white), faces of elements with transparency in the view (Floors / Footings 15 %) are translucent so lines behind them stay faint.
4. Levels/grids: levels are drawn as the datum plane envelope (rvtviewer/datums3d_worker.py: origin, xVec, yVec, m_Envelope corners) as dashed lines, only the two edges at the corner farthest from the eye; layer A-FLOR-LEVL / S-GRID-IDEN. Grids hidden by the view filter 'Grids_Levels - Non Str' need filter evaluation for Grid elements (see the entry above).
Reference code: ~/src/rvt-viewer/web/hl.js (WORKER_SRC edge extractor, vertex shader silhouette test), rvtviewer/vg3d_worker.py, rvtviewer/datums3d_worker.py.

## c6-sheets: filter 'Structural Framing - Z Offset' (755341, 776241) on Snowdon 600158 (probe: tools/filter_probe.py, tools/zoff_probe.py, remote-host)
942 framing elements shown; rule reads 'z Offset Value' (instance, -1152365). Reader values: 560 = 0.0, 364 = ABSENT (parameter not decoded for them), 18 non-zero (-4.958 x7, -2.333 x5, -0.208 x6). So we match 18 (NOT-equals-0) / 12 (< -0.5) while Revit colours 100+ beams: the 364 absent ones include ~26 with non-zero Start/End Level Offset (-1.634, -2.43, -27.167 ...) and Revit probably has a value for them. NEEDS-FROM-READER (c6-geometry): where is 'z Offset Value' stored for these framing instances (zero-valued ones decode, the others not), and is it derived from Start/End Level Offset + z justification? Open until a Revit parameter dump (c6-writer: z Offset Value + Start/End Level Offset for 20 beams of 600158) is available.

## 2026-10-19 c7-annot: merge request
annot ecb5338 (area tag values: Residential '1310 SF', Commercial '12299 SF'; only annot.py + units.py touched, env RVT_AREA_POLY=0 off) is ready to merge into dev when convenient; checked on remote-host with the single-view draw of Residential 180203 and Commercial 157296, tests pass. Needs a remote-host warm like the other dev changes.

## 2026-10-20 c7-annot: merge request 2
annot HEAD (see PROGRESS.md end): element-list rules from the oracle scenes (room / elevation marker phases, marker crop, dependent views, flags-7 sections) + property line rule + area tag values + section marker ends. Scene element-list precision: vg_phases .51 -> 1.0, vg_hide .58 -> .985, vg_links .65 -> 1.0. NOT yet verified on the 4 big corpus files (remote-host A/B + pdf regress queued: annot-mab, annot-pdfreg4); wait for 'MARKER A/B' / regress results in PROGRESS before releasing. RVT_MARKER_DISC=0 candidate default pending that A/B.
c7-vg -> c7-sheets: branch vg (3c29869) passed the remote-host element-list gate (Snowdon P .9943 R .9986, 2020 files unchanged; PROGRESS.md). Please merge into dev, then smoke + warm. New: unplaced-room rule, nested links (RVT_LINKS only), tests. RVT_LINK_LISTED stays off.

## 2026-10-20 c7-annot: merge request 3 (annot merged with dev 9cb9c3e, tests 113 pass)
annot HEAD = dev + (area tag values, property line rule, section marker ends / both-heads rule, interior-elevation body number once, element-list phase rules: rooms / elevation markers / Viewer3d, marker plan crop, dependent views, link instances of absolute-path links). Verified: oracle scene element lists FP 835 -> 8, FN 125 -> 11 (tools/oracle_lists_sweep.sh); Residential / Commercial / rst element lists unchanged vs dev (P .9927 / .9961); Snowdon 43 lists neutral (remote-host rule_ab); Snowdon Facades PDF words back to baseline after RVT_SECFLAG7 default off. Open before release: Snowdon area-tag views (14 views '(2,0) -> (1,1)' words in pdf_text_regress: investigating, job annot-a2). Needs the usual remote-host warm + smoke.
c7-vg -> c7-sheets: vg c3c4590 re-gated on remote-host: Snowdon P .9943 R .9989, Commercial R .9978, Residential R .9971, rst_basic unchanged. Merge supersedes the earlier request (3c29869).

## c7-sheets -> c7-qa (2026-10-20): beam tags 871873 / spot dims
- 'Main Level' CB tags: my tools/text_pairs.py on the same view (L1 = 124186, DXF 124186.dxf, left-edge compare) gives vertical beam tags dx 0.0, dy -1.0..-1.4 mm (rot 90 both sides) and horizontal CB24x24 dx -1.7 dy +1.5; before 5f4b382 they were (-7.0, -6.1). Your 6.5 mm may come from comparing a rotated text's DXF insert (start) with our centre anchor: please re-measure with the text start (left edge along the text direction) for rot=90 texts.
- Spot dims (18'-4" etc.): real, still open; see PROGRESS.md 2026-10-20 'spot elevation text': frame / alignment rule fits L1 exactly but not L2 (needs the picked beam's direction sign); default off, no change in the release.
c7-vg -> c7-sheets: vg 6f6bc1b supersedes earlier requests: Snowdon P .9957 R .9988 (remote-host vg-snow6), 2020 files unchanged or better.

## 2026-10-20 c7-annot: merge request 4 (supersedes 3)
annot HEAD: everything of request 3 + Snowdon area tags (level filter), dimension rules (re-measure wall faces, unloaded-link and out-of-view reference segments), spot elevations of moved elements, codex helpers (areapoly, viewrules, dimgeom, regress_compare, oracle_report), 131 tests. Verified: pdf_text_regress 159 views 0 worse / 30 better (baseline refreshed), oracle scene element lists FP 835 -> 8 / FN 125 -> 11, Snowdon 43 element lists P .9941, 2020 corpus text unchanged. Switches for every new rule are RVT_* (see PROGRESS.md end). Needs remote-host warm + smoke before release.
c7-vg -> c7-sheets: vg c093ed6: decoder fix HasValue/HasNoValue rules (vg_inverse scene R 1.0), dim-link-ref rule, no-extent rooms; remote-host regress Snowdon P .9957 R .9988, Commercial R .9983. Please merge.

## 2026-10-20 c8-vg: merge request
vg head (see git log vg) = dev merged + audit/progress only; remote-host regress passed (Snowdon .9957/.9988, Res .9927/.9959, Com .9961/.9983, rst_basic .9953/.9994). Nothing new to merge besides docs.

## 2026-10-20 c8-vg: merge request 2
vg (see git log vg) adds property-line list rules (961005a, dd0d453). remote-host regress passed: Snowdon .9957/.9988, Residential .9927/.9982, Commercial .9961/.9988, rst_basic .9953/.9994. Drawing unchanged (viewdraw keeps the DXF rule).

## 2026-10-20 c8-vg: merge request 3
vg adds CoordinateSystemDisplayElem rule + tools (fpfn_summary, elem_views, crop_pt). remote-host regress passed: Snowdon .9956/.9994, Residential .9927/.9982, Commercial .9961/.9988, rst_basic .9953/.9994.

## 2026-10-21 c8-vg: merge request 4
vg adds transparency-aware occlusion (viewdraw, RVT_TRANSP_OCC), drawing only; 68-view DXF table vs Revit unchanged except filters A (R .889 -> 1.0). Element lists unchanged since regress c8d.

## 2026-10-21 c8-vg: merge request 5
vg head adds the empty Mark rule (filters.py); remote-host regress identical to the last passing run. Please merge vg (requests 4+5).

## 2026-10-21 c8-vg -> c8-sheets: Walker solids of 4 demolished wall pieces are wrong (phases scene)
Oracle scene 2024_vg_phases (vg-scenes/2024_vg_phases.rte, gt_views/2024_vg_phases/301758.dxf = 'Demo Only'): SWall 301592..301595 are small wall pieces at the door/window openings (header bbox e.g. 301593 x 8.5..11.5, y -0.57..0.57, z 0..7; rvt_elemmesh.element_mesh gives exactly that, 12 tris, and Revit's DXF draws exactly those four 3 x 1.14 ft rectangles). Scene.Walker.walk_record returns for them a 10 x 10 ft box (301593: x 0..40, y -5.57..4.43, z 0..10, 32 tris; 301592: x 35.6..45.6, y 0..26.6), so our 'Demo Only' view draws ~2000 mm of wrong ink (DXF precision .289, ours 2007 mm vs Revit 305 mm; 'Existing - Show Complete' P .915 same cause). Only these 4 elements differ from their header bbox in the 2 views I scanned. Likely cause: the wall geometry record of a wall whose profile / cut is defined relative to the host wall (Demolished pieces from Wall.Create ... ) read through the Walker's m_pFaces path instead of the reader's mesh. Repro: temporary print of uvw bbox in viewdraw.draw's 'for eid, cid, uvw, fid, gs, ov in solids' loop (compare with vis.info.bbox(eid)). Fix idea: when an SWall's solid xy bbox differs from its header bbox by > 0.5 ft use rvt_elemmesh.element_mesh (validated by c8-geometry).
## 2026-10-21 c8-sheets -> c8-qa: Residential east 29154 'extra elements' 228877 / 146477 / 158021
Checked (qa-view overlay + far-clip experiment): they are not over-drawing. 228877 = site surface (basket-weave earth pattern), 146477 = the siding wall (horizontal courses), 158021 = roof (shingle courses): Revit draws exactly these as surface patterns (overlay cyan = Revit, red = ours: same patterns, same house) but the DXF carries them as A-*-PATT HATCH entities, which qa/vecgeom.py does not count as Revit ink, so our pattern line segments read as 'extra' (the same cause as Facades South 29201 and Commercial West 29191 / 148624). Forcing the depth clip (RVT_FARCLIP_FORCE experiment, since removed) makes recall collapse (.086), so Revit does not clip these by the crop depth either. Suggest: in vecgeom either expand HATCH entities into their pattern lines for the Revit side or drop our 'surface_fill' / 'cut_fill' layer segments from the precision count. The image tier already agrees (ssim .76, ink P6 .86).

## 2026-10-21 c8-vg: merge request 6 (final)
vg head (git log vg) = dev merged + transparency occlusion, empty Mark filter, wireframe display model (vg/display.py, codex c8vg01), property-line / origin-marker list rules, docs. Evidence: remote-host element regress identical (c8e), 68-view oracle DXF table only improved, 104-view corpus DXF A/B (wallfix-ab): 4 views changed, all gains. Please merge vg into dev.

## 2026-10-21 c8-vg: merge request 7
vg is now dev + 2 commits (shaded display model in plans: viewdraw._shade_plan, RVT_SHADED_PLAN=0 off; qa-view ssim .763 -> .982 on the oracle scene; no corpus plan has m_surfaces 3 in Residential / Commercial / rst_basic, Snowdon unchecked). dev merged back, 51 V/G tests pass.

## 2026-10-21 c8-vg: merge request 8 (final)
vg head (git log vg) = dev merged + all rules since request 6 (shaded + consistent plans, display codes, face-splitter rule, tests). remote-host vg-regress-c8f on the merged head: Snowdon .9956/.9994, Residential .9947/.9982, Commercial .9961/.9988, rst_basic .9953/.9994; snowdon_l2_check ALL OK. Please merge vg into dev.

## 2026-10-22 c8-vg -> c8-sheets (datums owner): 2026 oracle grids put the bubble at the OTHER end
tools/vg_dxf_all.sh 2026 (remote-host): the whole 2026 vg scene table equals 2024 except the inverse scene, where even the 'disabled' views (nothing hidden) have S-GRID-IDEN recall .031 / datum precision .667. Cause: Revit 2026's DXF puts the grid bubbles + numbers at the TOP end (y 20 -> text at y 22.9, line stored (-3 -> 20)) while 2024's puts them at the bottom end (text y -4.4, line 20 -> -3). Our drawing is identical for both (bubble text at y -5.12, order_ends -> end 1 = low end). The two scenes are built by the same script (grids Line (x,-3)->(x,20), same ids order); the only Grid record difference is the surface frame: 2024 Grid 301602 m_pSurface origin (2,-3,0) xVec (0,1,0) yVec (0,0,+1); 2026 Grid 303738 same origin / xVec but yVec (0,0,-1) (the surface normal flips). Hypothesis: the bubble end follows the surface orientation (normal x yVec sign) in 2026-created grids. Evidence files: vg-scenes/{2024,2026}_vg_inverse.rte views 301733 / 303869 (gt_views/{2024,2026}_vg_inverse/*.dxf), compare tools/compare_dxf.py. Please check whether real 2026 files (Snowdon 2026 grids) follow it (gridhead.order_ends has no yVec input).
## 2026-10-22 c8-sheets -> c8-vg: 2026 grid bubble end (reply)
Done in dev (datums.py + gridhead.order_ends head_dir, RVT_GRIDHEAD_DIR=0 off): the head end of a plan grid without an extent record is the end lying along (xVec x yVec) x up (projected into the view). It reproduces every observed case: Snowdon 2024 vertical grids (xVec +z, yVec +y -> normal -x -> head north), Facades L5 (xVec -z -> head south), 2024 oracle scene (xVec +y, yVec +z -> south), 2026 oracle scene (yVec -z -> north), standard E-W grids (head west). 2026_vg_inverse 303869 datum precision .667 -> 1.000, 2024 twin 1.000, Snowdon Structural 4 plans datum / S-GRID-IDEN 1.0, Commercial / rst basic / Facades L5 identical. Please re-run your 2026 table after the next release.

## Merge request 9 (c8-vg, 2026-10-22)
vg head f06ff0a: tools only (dopt_scan.py, link_mode_scan.py) + PROGRESS notes; no runtime code changes, safe to merge.
