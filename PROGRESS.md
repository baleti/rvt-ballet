# rvt-sheets progress log
## 2026-10-12
- Stage 0: repo, DESIGN.md, HOOKS.md. Oracle jobs written (oracle/viewdump.cs, viewexport.cs, format in oracle/VIEWDUMP_FORMAT.md), request filed in ~/rvt-research/NEEDS-FROM-ORACLE.md (+ message to session 181).
- First record findings (2020 rst_basic): sheet viewports = Viewport records owned by the sheet (m_ownerDBViewId), m_offset/m_scale/m_dbViewId; ScheduleInstance on sheets; DBViewPlan carries view range, crop (Viewer.m_boundedSpace), category/filter/element overrides.
- rvtsheets/data/category_types.json: built-in category id -> CategoryType (Model/Annotation/AnalyticalModel/Internal), taken from the Revit oracle CAT rows (Revit API enumeration data, like the reader's category_names.json); regenerate from gt_views/*.views.
- Stage 1 settings validated vs Revit (tools/check_settings.py; 2020 rst_basic + 2026 rosetta): view name/scale/template/detail level/discipline/phase/phase filter, view range (offset order cut,top,bottom,depth,underlay; 2026 renamed fields), crop box (Viewer.m_boundedSpace bounds=[max,min], active = m_boundActive x/y), hidden categories (IckyExcludedCategoriesSet), category/filter/element overrides, filters + categories, viewports (sheet xy = m_offset + scale * view uv; empty view = 0.2x0.15 ft placeholder box), title blocks, sheets, object-style pens/colours, line patterns: all 100% except 2 internal views.
- Element visibility (tools/check_elements.py) vs FilteredElementCollector(doc, viewId): 2020 rst_basic P .959 R .984, Commercial P .82 R .98, Residential P .85 R .95. Rules learnt: header vflags bit0, category types (data/category_types.json), owner view, phase filter table (presentation idx 2..5 = Existing/Demolished/New/Temporary; 0 hide/1 by category/2 overridden), section near plane always + far plane when active, plan range incl. underlay, 3D section box (ModelClipBox.m_viewer3dId -> Viewer3d -> view), datum/marker rules.
- Stage 2/3 first drawings: title block from symbol saved graphics + labels (FamilySymbol.m_tagNoteData with sheet/project params), plan + section content from saved graphics walked with view conditions (GConditionDir comp 10/0/8, GConditionCut 6/7, detail level, Selected=false), solids tessellated by the reader, cut at the cut plane, projected feature edges with numba z-buffer HLR, model pens per scale. screenshots/2026-10-12_residential_A-2_v1.png. Not yet: fill patterns, annotations, viewport titles, drafting/3D/legend/schedule views, Revit image comparison (viewexport queued at the oracle).

## Fidelity 2026-10-12 14:00 - element sets vs Revit (FilteredElementCollector(doc, viewId)), tools/check_elements.py, rows = all non-schedule views of each oracle file
| file | views | plan P/R | section P/R | 3d P/R | drafting P/R | ALL P/R |
|---|---|---|---|---|---|---|
| 2020_18_rst_basic_sample_project.rvt | 39 | 0.906/0.969 | 0.934/0.991 | 0.975/0.982 | 1.000/0.999 | 0.959/0.984 |
| 2020_19_Commercial_Sample_Project.rvt | 24 | 0.850/0.956 | 0.724/0.983 | 0.983/0.996 |  | 0.818/0.978 |
| 2020_20_Residential_Sample_Project.rvt | 25 | 0.792/0.911 | 0.843/0.956 | 0.898/0.987 | 1.000/0.978 | 0.851/0.955 |
| 2024_43_Snowdon_Towers_Sample_Structural.rvt | 60 | 0.922/0.954 | 0.975/0.989 | 0.990/0.982 | 0.969/0.963 | 0.958/0.974 |
| 2026_view_a_viewport_move_base.rte | 13 | 0.901/0.890 | 1.000/0.875 |  |  | 0.927/0.886 |
| 2026_view_b_scale_base.rte | 13 | 0.901/0.890 | 1.000/0.875 |  |  | 0.927/0.886 |
| 2026_view_c_crop_base.rte | 13 | 0.901/0.890 | 1.000/0.875 |  |  | 0.927/0.886 |
| 2026_view_d_range_base.rte | 13 | 0.901/0.890 | 1.000/0.875 |  |  | 0.927/0.886 |
| 2026_view_e_category_base.rte | 13 | 0.901/0.890 | 1.000/0.875 |  |  | 0.927/0.886 |
| 2026_view_f_filter_base.rte | 13 | 0.901/0.890 | 1.000/0.875 |  |  | 0.927/0.886 |
| 2026_view_g_element_base.rte | 13 | 0.901/0.890 | 1.000/0.875 |  |  | 0.927/0.886 |
| 2026_view_h_template_base.rte | 13 | 0.901/0.890 | 1.000/0.875 |  |  | 0.927/0.886 |
| 2026_view_i_detail_base.rte | 13 | 0.901/0.890 | 1.000/0.875 |  |  | 0.927/0.886 |
| 2026_view_j_phasefilter_base.rte | 13 | 0.901/0.890 | 1.000/0.875 |  |  | 0.927/0.886 |
| 2026_view_l_section_schedule_base.rte | 13 | 0.901/0.890 | 1.000/0.875 |  |  | 0.927/0.886 |
| 2026_view_sheet_base.rte | 14 | 0.838/0.882 | 0.875/0.875 | 0.333/0.111 |  | 0.835/0.821 |
Settings (tools/check_settings.py): every decoded field 100% on 2020 rst_basic + all 2026 rosettas (except 2 internal browser views). Rosetta a-g: each base/var change appears exactly once in the decoded model (tools/rosetta_diff.py). Open: elevation markers in Snowdon plans (included by the marker rule, absent from Revit's lists: +248 FP), datum extents in sections, Commercial sections P 0.72.
Image similarity: pending Revit exports (viewexport queued at the oracle; tools/compare_img.py ready: SSIM + ink precision/recall + chamfer).
- Constraint 2026-10-12: long CPU jobs go to remote-host via ~/.local/share/offload/h1run (see memory offload-remote-host).
- 14:10 Drawing coverage now: plans, sections/elevations, drafting, legends, orthographic 3D; text notes, linear dimensions (project units), tags (labels uncalibrated), grids/levels with heads, detail components/annotation symbols (instance transforms carry the view scale), filled regions, fill patterns (coarse fill, material cut), view filters evaluated on element params, element/category/phase overrides, wall-join cleanup, cut caps in HLR. Server: rvtsheets.server (mountable aiohttp sub-app, ./rvt-sheets serve FILE), HOOKS.md has the mount snippet for 187. Rosetta h/i/j/l decode exactly (template link + template-written view settings, detail level, phase filter, section + schedule instance).

## Fidelity vs Revit's own exports (2026-10-12 15:00) - tools/fid_images.py (+ fid_png_local.py), oracle viewexport PNG (3000 px FitToPage) + DXF per view
Sheets: SSIM (grey, gaussian 1.5 px) and ink precision/recall at 3 px after ink-bbox registration. Views: DXF linework precision/recall at 0.5 paper mm
(DXF frame = world coordinates for plans, view plane for sections; registration by FFT cross-correlation). View PNG metrics are not meaningful yet
(Revit fits the view's annotation extents; our view extents differ) and are not reported.
| file | class | n | SSIM | ink P | ink R | DXF P | DXF R |
|---|---|---|---|---|---|---|---|
| 2020 rst_basic | sheets | 8 | 0.819 | 0.921 | 0.543 | | |
| 2020 rst_basic | plans | 8 | | | | 0.703 | 0.816 |
| 2020 rst_basic | sections/elevations | 12 | | | | 0.437 | 0.768 |
| 2020 rst_basic | drafting | 5 | | | | 0.995 | 0.997 |
| 2020 rst_basic | 3D | 12 | | | | 0.337 | 0.284 (3D DXF frame not handled) |
| 2026 rosetta e (category override) | sheet V-100 | 1 | 0.950 | 0.941 | 0.767 | | |
| 2026 rosetta e | plan 'VR plan' | 1 | 0.977 | 0.954 | 0.988 | 0.914 | 0.984 |
Single-view details: rst Level 2 DXF P .911 R .972, Level 1 R .653 (area-reinforcement bars drawn bar by bar by Revit: not decoded yet).
Fixes driven by the exports: grid bubble end + offset, viewport title extension line drawn by Revit (not the family), title block images (logo PNG
found by pixel size), schedules (columns/headings/rows, title block revision schedules), sheet-owned text, text em = text size / 0.72,
line pitch 1.22 em, rebar unobscured, masses hidden.

## 2026-10-12 evening (c4-sheets, new session)
- `rvt-sheets warm` (parallel, memory-capped systemd scope, <= 4 workers, --remote-host, --refresh), READY.json, `/api/{mid}/cache.json`, page: cached
  badges, neighbour prefetch (server draws page requests before prefetches), arrow keys, sheet index with thumbnails, present mode. Cache key no
  longer includes the reader version (reader edits by c4-geometry made the demo cache cold). Residential 2020: 29 drawings warmed in 150 s (2 workers,
  3 GB cap), cached sheet served in 1-3 ms; tools/smoke.sh = headless demo check (standalone + viewer demo command).
- Fidelity fixes from Revit's exports (2020 Residential A-2 / building section / at grade): room tags (name + finish + comments read by param id;
  the reader's room param names were shifted, fixed by c4-geometry), window/door type marks (derived symbol -> m_masterId), dimension/elevation
  'suppress 0 feet' (4 1/2", 0"), viewport titles keep letter spacing (xml:space), header-less levels shown, level lines across the crop + 1/2"
  with heads outside the crop (datums no longer clipped by the viewport crop), material cut patterns from the bodies' face materials (rvt_mesh frs)
  and families at coarse detail (concrete footings), topography poche in sections (earth pattern under the cut profile), generic annotation /
  keynote labels from family params (all 27 keynote texts of 'at grade' match Revit), filled regions inside detail components (face GFilling:
  concrete, plywood, gypsum, earth hatches), masking regions + detail draw order, standalone views bounded by their crop.
- Known gaps found: family reference lines inside detail components are drawn (Break Line masks' outlines, diagonal reference lines) - not
  separable by node conditions/flags yet; instance-parameter-driven family geometry (break line sizes) uses the symbol default; level head fills;
  section/callout heads in plans; surface patterns in projection (roof shingles, concrete walls beyond); far-side elements in sections.
- 2026-10-13 (later): elevation fixes (family lines depth-tested, internal-style wall bodies occlude, slope depth bias), schedules (Window Schedule
  matches Revit's rows/values/order/grouped header), topo poche bounded + hatch-size guard (Commercial Details sheet 68 MB -> 2.7 MB), room colour
  scheme fills (Commercial Level 1), compound wall layers, PDF export. Robustness sweep (remote-host): 78 files, 71 pass, 7 over the memory cap
  (re-run with 4.5 GB). Cached timing (tools/timing.py): Residential 29 drawings, first render 242 s total (median 6.7 s), cached 1.0 ms median.

## Robustness sweep (tools/robust_all.sh on remote-host, 2026-10-13): 78/78 corpus files decode and draw (3 sheets + 3 views each), 0 failures
| year | files | sheets total | views total | max seconds | max peak RSS MB |
|---|---|---|---|---|---|
| 2017 | 6 | 37 | 339 | 172 | 4045 |
| 2018 | 6 | 37 | 339 | 400 | 3548 |
| 2019 | 6 | 37 | 339 | 413 | 3381 |
| 2020 | 6 | 41 | 305 | 192 | 3030 |
| 2021 | 9 | 37 | 370 | 411 | 3054 |
| 2022 | 9 | 37 | 370 | 399 | 3277 |
| 2023 | 9 | 37 | 370 | 504 | 2956 |
| 2024 | 9 | 88 | 289 | 416 | 3051 |
| 2025 | 9 | 88 | 289 | 400 | 3086 |
| 2026 | 9 | 88 | 289 | 976 | 3417 |
- 2026-10-13: surface patterns (elevations/sections), demo files re-warmed, smoke OK, demo-ready -> 70c6f8c

## Image similarity vs Revit's exports, final code of 2026-10-13 (remote-host job fid6, tools/fid_all.sh; mean per class)
SSIM = grey SSIM after ink-bbox registration of Revit's PNG (3000 px, FitToPage). Ink P/R of PNGs for single views are NOT meaningful (Revit fits
view extents + annotations, we fit model extents). DXF P/R at 0.5 paper mm; NOTE the DXF precision here still counts our hatch lines as extra ink
(Revit exports patterns as HATCH entities, not compared): compare_dxf.py now leaves hatch layers out (first-floor plan 0.668 -> see single runs);
sections 0.28 was dominated by hatch (north elevation: non-hatch layers 0.83).
| file | class | n | SSIM | ink P | ink R | DXF P | DXF R |
|---|---|---|---|---|---|---|---|
| 2020 Residential | sheets | 4 | 0.800 | 0.867 | 0.709 | | |
| 2020 Residential | plans | 7 | 0.767 | | | 0.598 | 0.819 |
| 2020 Residential | sections/elevations | 10 | 0.721 | | | 0.283 | 0.651 |
| 2020 Residential | drafting | 2 | 0.823 | | | 0.570 | 0.738 |
| 2020 Residential | 3D (shaded) | 6 | 0.473 | | | | |
| 2020 Commercial | sheets | 4 | 0.759 | 0.883 | 0.547 | | |
| 2020 Commercial | plans | 7 | 0.767 | | | 0.637 | 0.854 |
| 2020 Commercial | sections | 13 | 0.759 | | | 0.120 | 0.574 |
| 2020 Commercial | 3D | 3 | 0.705 | | | | |
Per-sheet SSIM, Residential: cover 0.91 (3D image, logo, drawing index added today: was 0.89 with ink recall 0.08, now 0.90), A-2 0.717, A-3 0.906, A-4 0.667.
Worst classes: elevations/sections (SSIM 0.45-0.69; Revit's north/south elevations 0.45), 3D Front/Back Yard (0.03/0.18: wireframe rows measured
before the shaded renderer went in for standalone views: Back Yard 0.18, {3D} 0.59), Commercial sections DXF P 0.12 (hatch + family linework).
- 2026-10-13/14: shaded 3D views (perspective renderer, cover sheet 3D image), sheet-list schedule, rotated images, hatch-free DXF metric, no topography contours in elevations (Commercial North DXF P 0.51 -> 0.74); demo files re-warmed, smoke OK, demo-ready -> 5383426
- 2026-10-14 fid9 (remote-host, final code): Residential sections DXF P 0.61 / R 0.63 (was 0.28 / 0.65), Commercial sections 0.57 / 0.53 (was 0.12 / 0.57)
  after excluding hatch layers and clipping our side to the crop in compare_dxf. Annotation test file Plan L1: SSIM 0.976, DXF 0.94 / 0.93.

## 2026-10-15 (c2-sheets, continuing c4-sheets) - branch c2-work
- Plan underlay (halftone projection of bodies in the underlay range, own hidden-line pass, drawn below the model): writer test file Level 2
  (2608) DXF P/R 0.48/0.31 -> 0.95/1.00.
- View range exception: floors, stairs (runs, landings), ramps whose top is within 4 ft below the view's bottom are drawn whole: Plan L2
  (303759) 0.94/0.63 -> 0.97/1.00 (S-STRS recall 0.40 -> 1.00).
- Default grid bubble end (patch from c4): S-GRID-IDEN recall 0.016 -> 1.00 on the writer test file; Commercial plan 32 unchanged (0.928).
- ProfileRefPlane (sketch planes) and 'Railing Rail Path Extension Lines' hidden (sketch-mode only).
- Elevation/section markers by view discipline (per-view element oracles of Residential, Commercial, rst_basic, Snowdon 2024, writer file):
  Coordination (4095) plans list no markers, Structural (2) plans no elevation markers; elevation arrow flags do not decide. Plan element sets:
  writer file P/R 0.52/0.65 -> 0.68/0.95, Snowdon plans P 0.940 -> 0.947, rst P 0.898 -> 0.904, Residential/Commercial unchanged.
- GArc/GEllipse with equal end params = full circle (elevation marker body '12.5mm Circle' was missing); family reference lines (no style) skipped
  in marker symbols.
- Reflected ceiling plans: look up from the cut plane to the view depth + underlay below the cut. DXF P/R: Residential RCP 36 0.773/0.938 ->
  0.799/0.940, attic RCP 9952 0.14 -> 0.38; Commercial RCP 36 0.713/0.850 -> 0.739/0.971, Mezzanine RCP 214395 0.713 -> 0.818.
  All 14 Residential/Commercial plans with DXF exports equal or better (table in the c2 scratch run, plans.sh).
- Open: writer test file doors/windows absent from Revit's exports (NEEDS-FROM-ORACLE 2026-10-15); attic RCP markers ('A-4' elevation tag shape).
- Elevation tags: square body + outline triangle (m_shape 0, m_ahFilled 0), family reference lines (cat -2000083) never drawn: Residential attic
  RCP 9952 DXF 1.00/1.00. compare_dxf now explodes DIMENSION entities (Revit exports dimensions as DIMENSION; our dimension lines counted as
  false ink before): Residential plan 32 0.67/0.89 -> 0.87/0.93 (dimension recall 0.99).
- Open (study): Residential plan 32 layer A-DETL-MBND (<Beyond>, recall 0.45) = some basement walls (e.g. 157245, z -8..-1) drawn by Revit
  through the first-floor slab 160217 (z -1..0) while other basement walls stay hidden; rule unknown (probe: scratch probe.py).
- Callouts drawn in their parent views; batt insulation as Revit's spline chain; datum heads without family reference lines; datums that miss an
  active crop region hidden; compare_dxf registration cell 2 paper mm (was >= 0.25 ft: 1:8 details misregistered).
- DXF P/R means 2026-10-15 (hatch-free, dimensions exploded, fine registration) vs fid9 (2026-10-14):
  | file | class | n | now P / R | fid9 P / R |
  |---|---|---|---|---|
  | 2020 Residential | plans (incl. RCPs) | 7 | 0.82 / 0.88 | 0.60 / 0.82 |
  | 2020 Residential | sections/elevations/details | 10 | 0.74 / 0.75 | 0.61 / 0.63 |
  | 2020 Commercial | plans (incl. RCPs) | 7 | 0.85 / 0.89 | 0.78 / 0.86 |
  Worst Residential sections: 'typ. door head' 237863 0.45/0.48 (wall/door head cut differs), 'typ. eave' 237841 0.51/0.40, building section 0.60/0.72.
- Spot slopes (triangle + rise/run text), section markers and callouts in section views (marker_in_section): Residential building
  section 228085 DXF P/R 0.60/0.72 -> 0.61/0.79 (A-ANNO-SYMB 0.04 -> 0.85, G-ANNO-SYMB 0.06 -> 0.93). 2026 IndependentTag layout (wall tags).
- Tried and reverted: '<Beyond>' hidden only by non-floor bodies (Residential plan 32 recall up, precision down, F1 flat).
- Hatching clipped to the view crop: Commercial 'Typ. Wall at Grade' (1:8) render 569 s -> 2.7 s (profile: 30 M shapely segments from
  surface/topography hatches over whole surfaces), results unchanged.
- remote-host tables 2026-10-15 (job sheets-dxf1/2, dev code; DXF P/R means):
  | file | class | n | P / R | fid9 (2026-10-14) |
  |---|---|---|---|---|
  | Residential | sections/elevations/details | 10 | 0.80 / 0.81 | 0.61 / 0.63 |
  | Commercial | sections/elevations/details | 13 | 0.81 / 0.77 | 0.57 / 0.53 |
  | Commercial | plans | 7 | 0.84 / 0.91 | 0.78 / 0.86 |
  Weakest: Commercial Typ. Parapet 196813 0.49/0.53, Canopy/Flat Roof 195606 0.70/0.44, Typical Wall Section 195581 0.59/0.81,
  Residential typ. door head 237863 0.49/0.51.
- 2026-10-15 (c4-sheets, new session): Commercial Typ. Parapet 196813 DXF P/R 0.59/0.67 -> 0.71/0.87. Causes: (1) 2D family region boundary edges
  (flags 6/14, not only bit 0) with visible line styles are drawn (Revit: C studs, deck, brick, break lines); styles of category -2000064
  (invisible lines, unnamed in this file) skipped; (2) GArray nodes (repeating details, e.g. brick coursing: m_numInstances copies stepped by
  m_stepTrf) walked; (3) with no stored draw order, view-owned elements paint over the model in id order when a masking region exists (mask hides
  model lines); compare_dxf applies masks like the SVG renderer. Regression table: remote-host job sheets-dxf3 (out/dxf3), not yet read.
- remote-host sheets-dxf3 (after the parapet fixes): Commercial sections 0.83/0.80 (was 0.81/0.77), Residential sections 0.80/0.82, plans unchanged
  (Residential 0.82/0.88, Commercial 0.84/0.91). No regression.
- Compound layers of cut floors/roofs drawn like walls (roof layers top-down at the type's widths): Commercial 'Typ. Canopy/Flat Roof' 195606 DXF P/R 0.70/0.44 -> 0.77/0.66 (A-ROOF recall 0.44 -> 0.78).
- Spot elevations (plans/sections; draft without Revit reference: target, leader, mm text from the style options): Snowdon Structural L1 draws 30, whole file 315 (nothing before).
- IndependentTag 2024 layout (m_taggedEntitiesCell.m_taggedEntities[].m_taggedId) + Type Name (-1002001) from the symbol chain: Snowdon Structural L1 beam/column tags were 66 empty boxes, now 'W14x109', 'CB24x24'...
  Needs Revit exports of Snowdon Structural to verify (NEEDS-FROM-ORACLE 2026-10-15 c4-sheets request).

## 2026-10-15 (c5-sheets, continuing c4/c2; task C Snowdon L2 parity)
Compared the user's Revit sheet (sheet_L2_revit_original.png) with ours; all fixes in dev (commits e899c32..):
- Grids: ExtentElem values run along -axis (free = -env hi, bubble = -env lo); 2D ends (m_freeEnd/m_bubbleEnd) win when set; 3D-extent grids in a
  cropped plan are clipped to the annotation crop (crop + offsets x scale) with the bubble at the clipped end. Snowdon L2 now matches Revit's layout
  (bubbles 1-9 top, E-A right); Commercial plan 32 S-GRID-IDEN recall 0.93 -> 1.00.
- View filters: inverse rule decoded (m_oInnerRule), 'Family and Type' resolved ('Views - Sheets' = NOT contains '_Working' hides every section marker
  in L2), missing parameter = no match for inverse rules; filters hide annotation/marker elements (marker category Sections -2000200 / Callouts
  -2000537 / Elevations -2000535) and are applied in visibility.elements (Revit's collector honours them): Snowdon plans FP 444 -> 417, no recall change;
  section viewer-flag rule dropped (Top of Footing lists all 6 sections).
- Tags: orientation 1/2 rotation (2024 cell and 2020 element field), label frame of 'Structural Framing Tag' not drawn, static family text in tags
  ('x' between width/height), built-in type params under unsigned ids (door tags Width/Height). Residential plan 32 text recall 0.43 -> 0.83.
- Units: Revit 2022+ m_formatOptionsMap (units.du_of) - 2024/2026 dimension/spot/tag text was mm before.
- Spot elevations without leader: bare text at origin + m_ArrSegInfo offset, rotated along the picked beam; framing wholly above the cut plane hidden in
  structural plans; hidden subcategory (V/G) lines and solids not drawn (Location Lines, Light Source); elevation marker detail/sheet number labels.
- Colour scheme legends (ColorFillLegend), text-note wrapping by width, annotations kept whole when touching the annotation crop (sheets).
- Topography profile clipped to the crop by interpolation: ground poche back in elevations. Residential east DXF P/R 0.85/0.77 -> 0.90/0.85.
- DXF P/R now: Residential plan 32 0.876/0.942, building section 0.626/0.793, east 0.899/0.851, south 0.860/0.849, cross 0.853/0.931; Commercial plan 32 0.910/0.961.
- Not solved: Snowdon L2 dims 595385/6 and beam 640539 absent from Revit's collector for unknown reasons (beam handled by an above-cut rule for
  structural plans); level head quadrant fills (not in the saved head graphics); stairs path UP/DN text; family labels of appliances ('REF.', 'DW');
  Snowdon Revit exports (job 0190) still pending for a numeric check.
- FEATURE-AUDIT.md written (done/partial/missing per view-dependence feature).

SWEEP DONE (c5-sheets, 2026-10-15 19:20): robust2 (final dev code d85f83..7860505) 78/78 files OK (rme_advanced 2017/05 needs the 4.5 GB cap: peak RSS 5.5 GB, was 3.6 GB in robust1; likely the underlay occluder meshes - TODO). Demo files warmed on remote-host (Residential, Commercial, 2026 template, Snowdon 2024 Structural, Snowdon 2026 Facades; 0 failed) and smoke OK on the dev code. No remote-host jobs of mine running: remote-host is free for c5-geometry.

## 2026-10-15 (c2-annot)
- Text-note leaders (arc through anchor/elbow/end, leader-style arrowhead): Residential plan 32 G-ANNO-TEXT recall 0.02 -> 1.0.
- Control API keys cat/paper/part/anchor on every prim (CONTROL-API.md).
- Levels in elevations/sections: view extents (free/bubble along -axis) clipped to the annotation crop; Commercial North text recall 0.37 -> 1.0.
- Findings (open): stair path UP/DN (StairsPathElement has m_upText/m_downText, path = S-STRS-ANNO line along run centre + 90 degree arrow; ends at the break line (cut) or the run end; our break line sits one tread higher than Revit's: basement stair Revit break between treads 4/5 at cut -4); REF./DW/W appliance labels are not in any saved record of the symbol (m_tagNoteData empty); qa-view text 'moved'/'missing' for right-aligned text and multi-word door tag comments are QA artifacts (Revit splits 'vision lite' in two MTEXT; our SVG anchor 'end' vs DXF left insert).
- Level extents rule (Commercial DXF-verified): ExtentElem ends t run along the view's RIGHT axis from the level's own origin (P = o + right * t); bubble end = right end; free end 0.0 = unset -> 3D free end. Text recall: Commercial North 29181 0.37 -> 0.90, Building Section 173631 0.66 -> 1.0, Typical Wall Section 195581 0.17 -> 0.44 (QA run with RVTSHEETS_HANG=1 for marker texts outside the framing).
- Property line labels (Commercial Site 29237, 16 texts): Revit computes them (no record), centred NOT on the segment midpoint (offsets -160..-354 in along the line); sketch dims 228876.. are hidden sketch dimensions. Unsolved.
- remote-host memory rule: qa.sh/dx.sh now MemoryMax 2G; run only single-view checks on remote-host.

## 2026-10-15 late (c5-sheets): release 2 + new items
- Released: dev (incl. annot: leaders, level heads/extents; scene JSON endpoint /api/{mid}/view/{id}.json; title-block text wrap) -> master 14c9361, demo-ready moved,
  5 demo files warmed on remote-host and pulled (keys: Residential 4e092196, Commercial 90916788, template 03dbeefb, Structural e6a9e634, Facades c9bee575), smoke OK from the demo tree.
- In dev after the release (NEXT RELEASE needs re-warm): property lines in site plans (C-PROP-LINE recall 0.08 -> 1.00; Residential site plan DXF R 0.69 -> 0.80,
  Commercial site 0.885 -> 0.943), stairs path UP/DN texts (Residential 32 text recall 0.83 -> 0.91, Commercial 32 0.82 -> 0.97).
- Tried and dropped: windows behind the section's front partition (building section): Revit shows them although our depth test hides them behind wall 146663
  (cause unknown); appliance labels ('REF.', 'DW'): the text lives in a family parameter 'Label' but no label node exists in the symbol graphics we read;
  colour legend 'Calculating...' placeholder (no placeholder entry in the scheme).
- (dev, after release 2) level head cross + NW/SE quadrants; elevations list every section line crossing their plane; doors/windows depth tolerance 1.5 ft;
  stacked-wall parents no longer occlude in sections/elevations: Commercial elevations DXF R east 0.66 -> 0.80, south 0.69 -> 0.85, north 0.91 -> 0.99, west 0.84 -> 0.91;
  Residential south R 0.88 -> 0.92. Next release needs re-warm + smoke.
- RELEASE 3 live (master 46d8b05, demo-ready moved; keys Residential ce167984, Commercial 70c1a496, template 0aed3691, Structural bb00e52b, Facades 9cf21e84; warmed on remote-host 21:19, smoke OK from the demo tree).
  Contains: annot (leaders, level heads/extents), Rust tessellator, level head quadrants, elevation section markers, door/window depth tolerance, stacked wall fix, property lines, stairs UP/DN. Robust sweep of release 3 queued on remote-host (robust5).
- 2026-10-15 (c2-annot, 2nd round, all verified with tools/compare_dxf.py / qa-view on single views):
  * Stair paths (StairsPathElement): line + open 90 degree arrow (type 1/16") + UP/DN text. Rules from 7 Revit DXF views: tip stops m_distanceToCutMark (1/8" paper) before the break; break = riser line floor((cut - base - eps)/riser) - 1 treads from the start; underlay stairs (below view depth) UP over the whole run; stairs inside the range but wholly below the cut DN from the top over floor((4ft-eps)/riser)-1 treads (whole run when the rise <= 4 ft); UP text centred beyond the start when cut, else left of the start (0.185" paper). Residential plan 32 S-STRS-ANNO recall 0.22 -> 0.86 (basement >= 0.97), text recall 0.83 -> 0.91. Single-run stairs only.
  * 2D filled regions with curved edges (scene._fills_from_faces): boundary polylines use the interior edge points, loops chained when the reader returns none (Help Button symbols, circles): Commercial Level 1 A-ANNO-NOTE 0.13 -> 0.83, Typ. Parapet DXF P/R 0.71/0.87 -> 0.74/0.88.
  * Room tag label frames drawn (suppression only for IndependentTag framing tags): A-AREA-IDEN 0.02 -> 0.94. Text note border box (type m_textBoxVisibility; margin = leader offset): G-ANNO-TEXT 0 -> 1.0. Commercial Level 1 DXF recall 0.962 -> 0.983.
  * tools/compare_dxf.py: MISS_LAYER=<layer> [MISS_CELL=ft] lists clusters of Revit samples without ink of ours.
  * Open: section line in Commercial Level 1 (view 32): Revit draws a head symbol at BOTH ends and extends the tail end 7.1 ft (views 36/157296 show head + 3/32x3/8 tail); G-ANNO-SYMB 0.88 there is this. Residential stair break line sits one tread too high (our own cut, not the path).
- Section markers in cropped plans (Commercial Mezzanine 214385): Revit draws the visible part of the section line with the head moved to x -37.8 (crop edge -35.9, 1.9 ft inside); clipping at the crop edge gave +0.02 there and -0.06 in Level 1 (view 32, head beyond the crop edge): rule unknown, reverted.
- Plan section markers: Revit clamps the front cut to the section view's crop width (m_boundedSpace origin + basis[0] * [lo, hi]) when it overshoots by more than 1/8" of paper (Commercial 173630: x -79.9..85.5 -> -78.4..79.4 exactly the crop edges) and to a cropped plan's crop with 0.2375" inset (Mezzanine head -37.8 vs edge -35.9); unchanged when the crop hardly cuts (Level 1 view 32: Revit shows heads at both ends, -87.0..85.5, rule unknown). Commercial 36 / Mezzanine G-ANNO-SYMB 0.90 / 0.57 -> >= 0.97, Mezzanine DXF P/R 0.919/0.956 -> 0.934/0.971 (with the next item).
- Plan elevation markers outside an active crop are omitted (Mezzanine annotation precision 0.55 -> 1.0).
- compare_dxf: MISS_LAYER / EXTRA_LAYER cluster listings.
- RELEASE 4 live (master 37e57e5 + merge; keys Residential c054e4a3, Commercial 57726b98, template 331e4210, Structural 73000a4c, Facades e2eec710): rebar bar by bar (Rebar sets + area/path
  reinforcement through the reader's rvt_rebar.rebar_centerlines; rst_basic S-RBAR recall 0.41 -> 1.00 on the pile cap section, plans 1.0), annot (room tag frames, stair paths,
  text note borders, markers, control API props), property lines only in the primary view range. robust5 (release 3) 78/78 clean, peak 3.8 GB; robust6 (release 4) queued.
- In dev after release 4 (next release): title block wrap only for texts with >= 3 spaces ('Drawn By' stays on one line).
- Stair plan symbol (viewdraw.stairs_symbol, plan views, single straight vertical run crossing the cut or wholly below it inside the range): per boundary a riser line + nosing line 1 in beyond (dashed 'Overhead 1/16"' below the cut mark, solid above), stringer lines (inner/outer, 2 in) with end caps, cut mark = 25 degree diagonal (slope 0.4675) with a 4-point zigzag (paper inches (-.0427,-.0203) (-.025,.0526) (.025,-.0536) (.0427,.0193)) centred at boundary kb on the run axis. Replaces the stair's own cut geometry. Residential basement R 0.914 -> 0.954, first floor 0.946 -> 0.959 (P 0.882 -> 0.872: matched samples removed from the denominator, no extra lines near the stairs), Commercial Level 1 R 0.983 -> 0.988. Not handled (old drawing kept): underlay stairs, several runs/landings, runs along the view x.
- c5-qa findings for Residential plan 32 (2026-10-16): dimension strings now identical to Revit's (65 of 65 segments; fixed halves rounding up in units._round and the zero-inch before a fraction), door tag texts matched, text recall 0.905 (0.96 with RVTSHEETS_HANG=1 markers); the qa 'extra' length strings are Revit's DIMENSION entities (their MTEXT lives inside the dimension block; qa should explode DIMENSION like compare_dxf does). Remaining: REF./DW/W (no record of the label text anywhere in the project: symbol graphics, tag note data, family records searched), dim 382006 (11' - 11") that Revit omits for an unknown reason, witness line starts of dims 234684/234712 (Revit starts some witness lines ~1 ft farther from the reference than the 1/16" gap: 22-sample clusters), section 228084 heads (Revit draws heads at both ends, line inset 2.07 / 1.19 ft: rule unknown).

## 2026-10-16 (c5-sheets, release 5 + dev)
- Release 5 on master (demo-ready 238dd45): opening carve (wall cut regions), level/grid head leaders (2026 East section qa 63 -> 97), stair plan symbol (annot), coordination plans list section markers, callout boundary, Rust index/hatch.
- dev after release 5: appliance family labels ('REF.', 'DW': family param 'Label', centred on symbol bbox, 3/32" Arial), annot dimension text rounding, rvt_fast.params/Doc, vectorised _feature_edges. Needs re-warm (key changed) + smoke before release 6.
- Open: 156499 basement dim strings flagged extra by qa-view (position offset not confirmed), cabinet counters in Residential kitchen, door-head detail 237863, robust6 results (remote-host, 78 files, so far 0 failures, peak 3.9 GB).
- Plan grids without ExtentElem: Revit's bubble is always at the envelope's low end along the line (checked on 20 grids: Commercial Level 1 and rst basic Level 1; D-H of rst sit at their east ends, xVec -1). The old north/west default was a coincidence of the low end. Writer test grids (GA/GB, 2026 fa_out dxf not on this host) not re-verified.
- rst basic checks (2026-10-16, qa-view with RVTSHEETS_HANG=1, single views): Level 1 text recall 0.67 -> 0.88 (grid bubbles), South elevation 0.56 -> 1.0, Longitudinal Section 0.13 -> 0.91 (grids + level extents + tag label wrapping at the label width), Residential plan 32 0.905 -> 0.929 (wrapped tags). Levels without ExtentElem span crop + the annotation offsets (1 in of paper, active or not): Residential building section A-FLOR-LEVL DXF recall 0.915 -> 1.0. Level head text positions agree with the DXF to ~1 mm (name bottom-aligned, elevation top-aligned); the remaining 'text-moved' 11 mm on rst level heads is qa-view's insert (top-left) vs our anchor for bottom-aligned text. Open: spot coordinates 'N 2799 / E 13062' (rst Level 2, G-ANNO-DIMS), 'DN' extra text in rst Level 2 (stair path text rule on a stair not seen before).
- 2026-10-16: spot coordinates (type 5, rst basic Level 2 G-ANNO-DIMS 0 -> 1.0); Snowdon L2 (c2-vctl ANNOT-FINDINGS): CW12"/CW10" wall tags (system family type via ...AttributesId, label separators + per-label number format), dimension 595385 (all witness refs elemId -1) no longer drawn; grid-head leaders not reproducible; joist system notes ('18LH04 @ Max 4'-0"', family 'Structural Beam System Tag', labels -1013419 Beam Type + -1010106 Comments of the JoistSystem) are drawn by Revit from the 76 JoistSystem elements (no IndependentTag): needs a Revit export of L2 to place. Dim 382006 (Residential, refs a StairsRun face tag 502) still unexplained.
- CORRECTION 2026-10-16: the 'low end' grid rule (8a3a726) was wrong for Snowdon L2 (numbered grids have lo = south, Revit heads north): 974a3e7 = N-S lines north end, E-W lines low end (consistent with Commercial, rst basic, Snowdon L2 sheet). Lesson: check the demo files' sheets (Snowdon L2 Revit png in ~/demo-state/dir/img) after any datum change.
- 2026-10-16 side-by-side with Revit's own view PNGs (gt_views/<file>/<id>.png) found the biggest annotation gap: Revit's picture holds ALL annotations (dimension chains left/right/bottom, section/elevation heads, colour scheme legend); our standalone view SVG framed the model only. view_svg now frames every annotation (no pad, text extents estimated; also outside a crop region): Residential plan 32 qa 85 -> 91.9 PASS (SSIM 0.74 -> 0.81, ink P/R 0.84/0.72 -> 0.88/0.79, text 0.984), rst Level 1 97 PASS. Commercial Level 1 now shows the Room Legend (qa score 90 -> 83: image registration against Revit's whitespace margin, to be re-checked by c5-qa; visually identical framing).
- Family filled regions: colour = graphic style of the face (GInfo category) (Commercial Help Button blue discs), family rich text now scaled by the instance (annotation) scale and rotated into view coordinates, aligned inside its layout box, with its text colour ('?' light grey).
- Bug fixed that my control-API change introduced: a list-valued `anchor` made saved-graphics rich text behave as anchor-mode text in svg.py / viewsvg.py (now excluded by the 'rtf' key).
- Open (seen in the side-by-side): Revit draws section heads at BOTH ends of the jogged sections in the primary plan (Residential A-2 right end head, Commercial); Revit room fills carry a stipple pattern (floor surface pattern?) we do not draw; kitchen counter fills (granite speckle).
- 2026-10-16 (side-by-side with Revit PNGs, rst basic): independent tag leaders (2020 m_leader: head -> tagged element, perpendicular to long thin ones), dimension alternate units below the primary text (type m_alternateUnits 2 + alternate format options; 2.91 text heights below), JoistSystem boundary sketch not drawn (cyan dashes in rst Level 1 / Snowdon L2: DXF P 0.992 -> 0.995 on rst Level 1). Tried and reverted: level line pattern from LevelAttributes' line category (rst 'Center' dash, but Commercial/Residential levels are solid in Revit although their type has the same category pattern: the rst dash must come from a view override). Remaining visible gaps: stipple pattern of room fills, kitchen counter hatches, section heads at both ends of jogged sections, joist system notes.
- 2026-10-16: level lines now use the level type's line category pattern (Center dash-dot: Revit's Residential / Commercial / rst pictures show dash-dot level lines; my earlier revert was based on a wrong reading of the Commercial PNG). Family symbol lines wholly in front of a section plane / behind its far clip are dropped (w decreases away from the viewer; planting 18 ft in front of the Residential building section, DXF P 0.622 -> 0.666). View SVG clips model content at the crop region with a clipPath (Residential north elevation).
- c5-sheets has been at its session limit (resumes 04:50); annot is unmerged since 6916f27: needs 974a3e7 and all later commits.
- Coarse-detail cut fill of walls/floors comes from the type's compound structure (m_coarseScaleFillPatternElemId / Color), not only the -1002106 type parameter: Residential basement (detail 1) concrete walls now hatch like Revit's PNG.
- Open puzzle (data in Revit DXF, rule unknown): plan section marker ends. Residential section A-3 (237763, straight, front cut y 18.35 .. -19.54): head y 18.35 / tail -19.54 in 'first floor' (no crop), head 8.345 / tail -20.14 in 'basement' (crop y -20.96..16.99; walls y -18.54..6.20). Section A-2 (228084, jogged): heads at both ends in every Residential plan, x -61.87 / -1.54 (first floor) vs -64.7 / 0.3 (basement) while the front cut ends are -63.94 / -0.35. Commercial 173630: -87.0 / 85.5 (Level 1, crop) vs -78.4 / 79.4 (uncropped) vs -78.4 / -37.8 (Mezzanine). qa-view reports these section-head texts (A-2, A-3) as missing in the basement.
- 2026-10-16 annot HEAD: every plan/section/drafting view of Residential, Commercial, Snowdon Structural, Snowdon Facades, Construction template draws without exceptions or *_error stats (out/annot/allviews.py, remote-host, 2.5 GB cap).
- Note: Snowdon Facades views show walk_error stats (424 over all views, e.g. 29201 South: 1), same on dev code: pre-existing walker failures (not annot), c5-sheets/c5-geometry to look.
- 2026-10-16 release 6 on master (demo-ready 3d50ef7, warm 5 files + smoke OK): annot 3d50ef7 (grid fix, view framing, tag leaders, alt units, level dashes), appliance family labels, centerline tick (open dot) for dimension refs to family instances, plan 'Elevation Swing' lines skipped, rvt_fast params/Doc, vectorised feature edges. robust6 (release 4): 78/78 OK, peak 4.0 GB.
- dev after release 6: viewport titles drawn after the view content (A-2 detail 5 'at grade' was hidden under white masks). Needs warm for release 7. Not solved: detail components with parametric geometry (anchor bolt dashed length 2.4 ft vs 0.3 ft in Revit), door head lines above the cut (not simply z-separable), 156499 dims.
- Generic annotation (keynote) leaders from FamilyInstance.m_leaders drawn; sheet A-2 side-by-side also shows detail 5 'at grade' title missing/cut ('Le' fragment) in ours: c5-sheets (viewport title / label).
- Level heads in cropped details (Commercial 1:8 / 1:24): bubble end inside the crop, free end outside -> head at the free end (left), mirrored head (text right of the marker): 195581 text 0.44 -> 0.83. Rule inferred from 3 views only (195581, 196813, 29181); counter-example data in out/annot/lh.py output.
- Section views: grids without extents clipped to the annotation crop (bubbles stayed 70 mm+ above the crop and fell outside the sheet's datum clip: rst S201 sheet lost every bubble), section marker lines cut at the annotation crop (framing of rst Longitudinal Section matched to Revit's PNG: qa 77 -> 81), tag leaders end on the nearest drawn point of the tagged element.
- 2026-10-16 robust7 (snapshot between releases 6 and 7): 77/78 OK; 2017/05 rme_advanced hit the 4.5 GB cap while a warm ran on remote-host, rerun alone: OK, peak 3.3 GB, 39 s. Releases 7 (9a780e7) and 8 (4b914c3) are on master (demo-ready = 4b914c3).
- 2026-10-16 dev (after release 8): callout head circle one radius beyond the head point (typ. wall DXF P/R .924/.918 -> .944/.942, annotation precision 1.0). Open: 'typ. eave' 237841 (R 0.82): Revit draws wall 206435 as one vertical line and a roof layer line we lack, ours cuts the wall and adds layer/projection lines (section plane position vs wall end?); window sill line in typ. wall.
- Legend 'Calculating...' row (Commercial): not a scheme entry (no m_isPlaceholder item; 8 entries only), source unknown.
- Section/detail grids with ExtentElem: P = o + D*t with D = view up (vertical grids) / right (horizontal), unset free end = 3D free end (same convention as levels); plan grids keep o - ax*t (equivalent for the verified cases). Commercial 195581 grid 1 bubble now on top as in Revit's PNG.
- Section marker lines in elevations/sections: cut at the crop (inset 0.2375") rather than the annotation crop (qa rst 1251893 81.2 -> 84.6; Residential East A-2 head still ~45 px above Revit's at 1:48 in the 1400 px render: exact inset unknown).
- Regression caught by looking at the Snowdon L2 render: c5-sheets' 'family curves above the cut' rule (6b0188d) hid every structural column symbol (168 lines); exempted categories -2001330/-2001320/-2001300. Residential 32 unchanged (P .907 R .956).
- 2026-10-16 robust8 (78 files x up to 12 views, dev ~e082e0b): 0 failures, 0 swallowed errors (walk/marker/stair/label...). Release 9 warm pending remote-host memory.
- 2026-10-16 release 9 on master (demo-ready 69c3a69). Section markers in plans, open: Residential 228084 (W->E line, look north) Revit draws the head circle 2 ft inward of ours and a second (tail) circle with labels that we omit (tail symbol 54337 is only a tick); A-3 and Commercial heads match. Tried x=+d for all ends (worse everywhere) and the head symbol at the tail (Commercial 214385 recall 1.0 -> 0.94): the rule needs data we do not have (symbol placement vs the bounded space ends / jogs).
- Section marker findings (not implemented): Residential 228084 (jogged, 4 points) Revit draws the head family (circle + labels) at BOTH ends; plan 32 (uncropped) head symbol origin at x=-61.87 (circle centre -62.87, outward at the lo end, symbol x axis = the section's right axis, y = look) with the line clipped there, tail circle centre -0.54 (inward at the hi end); cropped basement (156499): head centre -65.71, tail centre -0.65. Drawing the head family at the tail of sections with > 2 points improves G-ANNO-SYMB recall slightly (Res 32 .874 -> .878, Com 32 .879 -> .888, basement .629 -> .648) but 157296 loses 1.3 pts; positions need the frame x = right axis (not outward) and the clip rule. Residential sheet A-3 (basement plan) shows the missing right-hand 'A-2' bubble.
- 2026-10-16 dev: plan topography outlines (mesh boundary edges) fix C-TOPO: Residential first floor 180203 R .781 -> .901, Site plan 29237 R .798 -> .993, Commercial Level 1 R .861 -> .985. dxf_all sweep (73 views with DXF, 3 samples): mean P .78 / R .85 incl. unreliable 3D views; worst real views: typ. door head 237863 (.49/.51), Commercial Typ. Wall at Grade 196826 (.60/.78), Typ. Parapet 196813 (.69/.72), Residential building section 228085 (.67/.81).
- tools/unm_dxf.py FILE VIEW DXF lists our segments without a Revit counterpart by element; Residential Site plan 29237: symbolic precision .67 is dominated by planting symbols (230xxx) whose three extra diameter lines (flags 0x1088004, same as the matched outline) Revit does not draw, and by the subregion outlines of 160468/228877 (partly).
- 2026-10-16 record memo (RVT_FAST_REC_MEMO=1 default in reader.py): robust (2 sheets + 4 views): Snowdon Structural 21 s (memo) vs ?, 2017 rme_advanced 54.0 -> 33.8 s, peak 4039 -> 3894 MB, Snowdon Facades 28.6 -> 26.6 s, 2413 -> 2341 MB; output identical on Residential views. In dev, no re-warm needed (reader not in the key).
- 2026-10-16 far clip hypothesis for Residential elevations tested and rejected: dropping elements whose nearest point is more than D ft behind the plane (D = 13 / 20) lowers East DXF recall .893 -> .47 / .475, so Revit draws the far geometry; the left-wing elements (depth 17-61 ft) in 29154 that Revit omits remain unexplained (occlusion by ground/poche?).
- GComponentRef (graphic node with m_instanceInfo: nested symbol + transform) treated like GInstance: no change in prim counts on 2017 rst basic Level 2 (17 nodes) and no DXF change on the weak 2020 rst basic views, so left as unknown. Remaining unknown classes: GPoint, GBiFlipControl (controls), GImposter, GPolyMesh, GBitmap (images in families).
- 2026-10-16 robust9 (78 files x 12 views, dev ~9a780e7+): unknown graphic node classes: GPoint 4.1M (59 files), GBiFlipControl 309k, GComponentRef 70k (same payload as GInstance; no effect when drawn), GImposter 59k, GPolyMesh 44k, GBitmap 7.6k (27 files, images in families), GFlipControl 4k, GNurbSpline 3.6k (3 Snowdon files: now drawn), GScreenPlacer 105, GText 40 (Commercial Site plan: ' 1\' - 0"' scale text, not drawn). One memory kill (2017 rme_basic, 3.5 GB cap, remote-host under load).
- 2026-10-16 dev: section near clip = the cut plane (crop z lo clamped to 0 for non-callout sections; callouts keep their stored bound): building section 228085 DXF P/R .670/.811 -> .774/.865 (stairs / doors 1.5-13 ft in front of the plane were drawn, 80% of their ink absent from Revit's DXF); no change on the other 20 sections checked. check_elements recall drops (Residential .976 -> .967, rst basic .984 -> .978) because Revit's element list includes elements in front that it does not draw.
- 2026-10-16 Commercial detail callouts (196826 Typ. Wall at Grade, 196813 Typ. Parapet, 195606 canopy): crop z slab (callout near bound 26.4 / far 50.2 ft) keeps their stored bounds; unmatched ink is dominated by elements inside the slab (railings 214861 / stair 214608 at depth 32-48 ft: ours draws their treads ~3.7 ft HIGHER than Revit (blue horizontals at y 24..468 vs red at 618..1061 in the overlay), so the stair / railing placement in this view is wrong, not their visibility) - open.
- 2026-10-16 (c5-annot, new agent): merged dev; jogged sections draw the head at both ends (6b9a0f0); plan floor surface patterns (839a55f: Commercial 'Sand' stipple, view override surf_fg_visible honoured; Commercial 32 qa 83.1 -> 90.4, Residential 32 91.6 -> 92.7, other golden views unchanged or better). Open: head positions along jogged section lines (Revit insets 2.07/1.19 ft in Residential A-2, extends 7.06 ft in Commercial 32: rule unknown), kitchen counter speckle (casework surface pattern), red beams in rst Level 1 (S-BEAM layer colour?).
- 2026-10-16 callout near clip (RVT_NEAR0_CALLOUT experiment): clamping the near bound of callouts to the plane lifts 'typ. door head' 237863 from .492/.508 to .882/.784 but breaks 'typ. window' 236726 (.74/1.0 -> .678/.478: wall 146663 5 ft and window 159461 10-13 ft in FRONT of the plane are drawn by Revit there) and lowers 'typ. wall' 236647 recall .942 -> .883; all callouts of the building section share the same plane / bounds data, so the rule that keeps some front elements (callout-specific, maybe elements the detail is about / crop xy) is unknown; not adopted.
- 2026-10-16 dev: section / callout cut plane = the view's own cutter plane (DBView m_pCutter.m_pPlane.m_origin; callouts of a jogged section sit on different pieces: typ. door head on the first, typ. window / wall on the second 12 ft in front); replaces the crop near bound in planes() and visibility.volume. typ. door head 237863 DXF P/R .492/.508 -> .891/.936, other 25 sections / callouts checked unchanged (RVT_CUTTER=0 restores). Release 13 needs a warm.
- Kitchen counter speckle (Residential 32): casework is drawn from plan symbol curves, no model solids reach the surface-hatch path (tried cat -2000080: no effect); Revit's speckled countertop also has a different outline (L shape) than ours. Needs reader/family work (c5-geometry); dropped.
- 2026-10-16 (c5-annot) Snowdon L2: BeamSystemTag joist notes ('18LH04 @ Max 4'-0"': Beam Type ElementId resolved to the type name), SpanDirectionSymbol (class was swallowed as a 'type' by ElementInfo.is_type; labels Description + Default Thickness ('Foundation Thickness') + 'Elevation at Top' = level elevation + offset: '2VLI-6"/TOS(5'-6")'), spot elevations now read the picked element's up-facing face under the point (Revit shows 7'-4 1/2" / 4'-7" where the stored z = bbox top says 7'-7" / 5'-0"; 16 of 17 right). qa 124194: text recall 0.934 -> 0.978, score 81.4 -> 82.6; snowdon_l2_check has the new checks. Open there: dimension pair (871452 coped beam), L1_43_High (579516): Revit shows no framing/dims in orange, ours draws framing (view range / VG unexplained), angular dim '7.5deg', alternate-unit second strings.
- 2026-10-16 (c5-annot) spot elevations take the highest face triangle under the point (plane interpolation, plan-type spots only): Snowdon L1 (124186) text recall 0.748 -> 0.969 (sloped beams -4'-3 1/2" / -6'-9"), L2 recall 1.0 (score 83.2); level head text with fractional inches uses the project length format (sections/elevations: '-3'-5 1/2"'). Golden regress run 2 identical to run 1 on the 10 views. Open: 'C'/'L' (centerline symbol) texts in L1 (2 symbols, source element not found), Grid '9' text extra in Snowdon elevations.
- 2026-10-16 (c5-annot, round 5): property line segment tags (values + rotation along the segment) and contour labels (in the crop) on the Commercial site plan (text recall .17 -> 1.0, qa 46 -> 67); rst 'Section Wall' levels beyond the crop clipped to the annotation crop with their leaders (qa 60 -> 97); equality dimensions read EQ (flag 0x80); tags of elements outside the view hidden. Golden regress: unchanged except Commercial 173631 caught and fixed (a first version of the level clip dropped the Upper Parapet leader: always rerun annot_regress after datum changes).
- annot e2db863 merged (78d1c88); dev has hlr_visible Rust path. Release 14 needs a warm.
- dev: Rust hlr_visible + feature_edges, section head fit (release 14 candidates; needs warm)
- 2026-10-16 (c5-annot, round 6) Snowdon: dimensions whose referenced elements are outside the view are omitted (L2 38'-7" dim: wall 587033 outside_view_volume; qa text now 136/136 exact, 0 extra); dimension alternate units with unrestricted accuracy (1e-10 in the '_Working' styles) print all decimals ('236.5' = 19'-8 1/2" in inches) at a 1.73 text-height pitch, italic/bold from the style (627226 L3 TOS); allviews sweep of Residential / Commercial / rst / Snowdon Structural: no *_error stats. Golden regress identical to the previous run (173631 back at 87.9). snowdon_l2_check now expects 0 dimensions in L2.
- dev: levels outside the crop v-range dropped in sections (element precision +0.2..0.4 pt), tags with off-view hosts dropped from the list; release 15 candidates.
- dxf_all sweep #2 (dev at annot 20cd20f minus the level rule): per-view changes vs sweep #1: door head 237863 +0.83 (P/R .492/.508 -> .891/.936), Site 29237 +0.24, Commercial L1 157296 +0.16, building section 228085 +0.16, first floor 180203 +0.13, east 29154 +0.07; worst regressions -0.011 (rst South 98984), -0.009 (Commercial Mezzanine 214385). (the overall mean differs only because more views now score > 0.)
- 2026-10-16 (c5-annot, round 7) Snowdon Facades Block 43 elevation 593210: datum planes are finite (m_pSurface envelope): with an active far clip only datums whose plane reaches the view's depth slab are drawn (the 'Block 39' levels stop 24 ft before it and are absent from Revit); datums with a valid m_unplacedOwnerId (duplicate 'L3' levels) are skipped; level 2D ends stored head-left while the 3D ends say head-right use the 3D ends (Block 37 - Parapet). Text recall 0.923 -> 1.0, qa 71.3 -> 80.4; golden regress identical. Also: 2024 area tags (head in the orientation cell, 'SF' with digit grouping; area value of boundary-defined Areas still open: Snowdon 582458 '13,032 SF'), 2026-format Snowdon Structural views behave like 2024 (L2 text 136/136).
- dev: section markers in plans listed only when the plan's cut plane lies in the section's vertical extent (2026 rosetta var: 'Level 2' / 'Site' markers hidden like Revit; samples unchanged). Open: section 303741 (rosetta var) is listed in East/West elevations by us, not by Revit; and not listed by us in its own view.

## 2026-10-17 (c3-annot, claude3 takeover)
- merged dev. 828c4f3 compound wall layers: exterior side (layer 0) is the LEFT of the location line (curve m_dirVec, driver m_flip inverts, wall m_isFlipped = right) projected into the view; before, the strip order followed an arbitrary sign of the long-axis normal. Residential typ. door head 237863 DXF P/R .49/.51 -> .92/.97; Commercial 195581 .640/.904 -> .667/.957; 173631, 237841 up or equal; golden regress qa scores unchanged within 1 point (regress7.txt).
- Section marker ends (Residential A-3 basement): Revit head tip y 10.76 = top of the stair symbol, line end 8.345 = S-FNDN top 7.20 + 1.145 ft (0.2875" paper at 1:48); first floor: line = A-FLOR extents -18.40..17.25 +-1.15 (18.35 / -19.54 exact). A-2 left -60.72 - 1.15 = -61.87 exact. So ends = ink extents of the drawn model along the line +- 0.2875" paper; unresolved: A-3 basement bottom (-20.14 would need ink at -18.99) and A-2 right (-1.54 vs ink -3.45 + 1.15). Not implemented (needs the exact definition of the extents).
- Tried and reverted: hiding family instances whose bbox centre is in front of the section plane (door 147636 absent in Revit; but the plumbing fixtures behind it are also absent from Revit, so in-front walls probably occlude without being drawn).
- dev: stacked-wall parents draw no cut outline in sections (Commercial Typ. Parapet P .688 -> .966, Typ. Wall at Grade .621 -> .804). Open: A-WALL-PATT brick coursing lines Revit's DXF carries as cut pattern (Commercial wall sections recall .15).
- Commercial 196813: wall 148624's layers are suppressed by the view override cut_fg_visible False (wall_layers never called) yet Revit's DXF carries the brick coursing (A-WALL-PATT) there: the lines probably come from the layer material's other pattern slot (surface / background) when the cut foreground is off; relaxing wall_layers' plain-rectangle check alone changes nothing.
- 2026-10-17 (c3-annot) more commits on annot: cut_fg_visible False -> surface pattern in wall layers (196813 P/R .688/.719 -> .735/.876); tag leaders with elbow (shelf from m_elbowOffset, column tags end at the column top; rst 1253612 .661/.961 -> .705/.976; 87-view DXF sweep out/annot/dxf_all3.tsv -> dxf_all4.tsv: only improvements); sections / elevations skip datum planes not perpendicular to the view (Snowdon grid 598948; counts 8/8/6/6 = Revit DXFs). Open candidates from the sweep: 196826 Typ. Wall at Grade (.62/.82), 1300883 Ref Beam system (P .47), 195606 Typ. Canopy (R .75), cut-beam solid fill (Revit fills cut steel beams with the layer colour; ours outline only in rst 1253612).
- 2026-10-17 roof/floor layer lines for chevron cuts (see commit); sweep dxf_all5.tsv: only gains.
- 2026-10-17 rebar in plans (rst basic, tried and reverted): Revit's DXF holds no rebar in Level 2 (245443) and almost none in Ref Beam system (1300883) while we draw 3740 / 1258 bar prims (DXF P .855 / .47). Facts: Rebar sets (class Rebar, RebarInSystem) carry m_cellList.m_detailViewIds (views 515290 / 1250103 / 1292652 on some sets, empty on most; no link to which plans show rebar); Level 1 (range -5.74..1.97, cut .98) shows set 1377447 (z -4.25..-1.36), Level 2 (bottom -3.94, depth -5.91) does not (the set straddles the bottom plane); Foundation plans show sets lying between bottom and depth. Rules tried: per-curve range (hurts foundation precision .80 -> .60), per-curve cut crossing (Level 2 .855 -> .997, Ref Beam .47 -> .81, but Level 1 recall .998 -> .48), set straddling bottom (Level 2 -> .876 only). A per-view rebar visibility state (Revit 'Set visibility states') is the likely source: not found in the view or rebar records yet.
- Hidden-line experiment (dashed hidden parts of structural columns / framing in sections via DepthBuffer.hidden_parts): no change in the S-COLS-HDLN recall (.039 of 1216 mm in Commercial Canopy 195606), A-DETL-HDLN .014 in Typ. Parapet: Revit's HDLN ink is not the occluded part of our edges; reverted.
- Commercial canopy 195606 S-COLS-HDLN: Revit's column lines run view v 0.54 .. 2.54 (x 35.2 .. 35.5) while our family symbolic lines of columns 182970 / 182968 end at v 0.5 / -1.4: the column symbolic geometry is parametric (column height / offsets), same limitation as the anchor-bolt dashed line in Residential A-2 detail 5: needs parameter-driven curve evaluation (family constraints), not a visibility issue.
- 2026-10-17 topography silhouette edges in sections (dxf_all6.tsv).
- 2026-10-17 family curve flag bits in sections (0x80000, 0x1000000, 0x200): skipping any combination trades precision (+0.5..+5.5) for recall (-0.4..-1.8) on Residential sections; no clean separator found (tested per-mask on 29191 29154 29181 228085 237764); reverted.
- 2026-10-17 AngularDim drawn (Snowdon: 44 elements, 13 views); RadialDim still not (Snowdon L3 TOS 1; Commercial's 17 are in no view).
- 2026-10-17 span direction symbol / BeamSystemTag: m_actualSymbolId (instance symbol copy with parameters applied) instead of the shared type symbol; Revit's arrows reach the floor boundary (Left/Right/Top/Bottom x scale).
- 2026-10-17 foundation unobscured in plans (<= 12 ft below the cut, heuristic); Snowdon DXF sweep (26 views, snw_old/new.tsv) used for the check.
- 2026-10-17 framing below a floor in discipline != Structural plans is occluded by the floors above (under_occ).
- 2026-10-17 L1_43_High (579516) framing: occluder variants (slack above the cut, floor top at or above beam top) do not help (P .686 -> .673 at best); joists at z -6..-3.5 sit under floor 670327 (z -4.3..-3.5) and Revit still omits their symbolic lines; rule unknown.
- 2026-10-17 section marker viewerFlags rule (!= 7 instead of bit 2).
- 2026-10-17 framing hidden-line geometry gated by display.m_showHiddenLinesVal == 2 in sections.
- 2026-10-17 generalising the hidden-line gate to every family category (flags 0x1088000 without 0x8000000) loses recall (Snowdon East .959 -> .823); only framing is gated.
- 2026-10-17 golden regress on merged state (regress8.txt): all views equal or better (Typical Wall Section 66.9 -> 85.9, building section 87.4 -> 86.6).
- 2026-10-17 gating hidden-line style family curves per category (-2000151 generic models, -2001300 foundations, -2009030): no gain (foundations: P +1..+2 but East recall .959 -> .827).
- 2026-10-17 NOTE: the gt_views PNGs are rendered from the DXF with the DXF layer colours (S-BEAM brown, A-ANNO-DIMS orange): colour differences against them are not Revit's real colours (do not chase them); qa ink scores of Snowdon plans (L4 62) are image-registration effects while DXF P/R is .97/.98.
- 2026-10-17 GConditionCut nodes follow the cut plane (scene.py marks solids 'cutnode'; viewdraw shifts them onto the cut plane in plans); sweep dxf_all7.tsv.
- 2026-10-17 hidden-line gate for framing extended to plans of discipline != Structural.
- 2026-10-17 generic model families hidden-line geometry gated in plans.
- 2026-10-17 dxf_all8 (annot merged with dev head 5280400): identical to dxf_all7 except the rst sections, where c5-sheets restricted the framing hidden-line gate to Revit 2022+ files (_rvt22), which restores the 2020 rst numbers (Cross Section P .877 R .954, Longitudinal P .988 R .966). Generic-model gate (cid -2000151) has no 2022 restriction (Residential plans unaffected).
- 2026-10-17 dim 382006 explained: dimension plane z -8 below the plan's view range bottom (0): omitted (annot.dimension).
- 2026-10-17 witness gap per reference (m_gapToElt): windows 0.027-0.030 paper ft.
- 2026-10-17 RadialDim (Snowdon L3 TOS, 1 element): Revit block = radius line from m_center to the point on the circle (m_refPnts[0]), a short arc on the circle near the point, filled arrowhead at the point, primary text (radius, lockedValue) and an alternate-unit text; not implemented (one element in the corpus).
- 2026-10-17 VolumeOfInterest (scope boxes) skipped in drawing.
- 2026-10-17 above-cut framing hidden in all plan disciplines; NOTE for c5-sheets: visibility.elements still lists them (FP framing z 3..7.6 above cut 0.1 in L1_43_High, 206 elements) - the Revit collector omits them.
- 2026-10-17 dims with RvtLinkInstance references (29 of 30 absent from Revit lists): already omitted by dim_hidden_ref, no drawing change.
- 2026-10-17 walls/floors wholly above a plan's cut are FP in the element lists (Parking 23 walls) but the drawing already drops them (solids are clipped at the cut): no drawing change.
- 2026-10-17 robust sweep #4 (release 20 + annot, 78 files x 12 views): 77/78 OK, 0 swallowed errors; the memory fix (hatch dash guard) took the 7 kills of sweep #3 down to 1 (2017/05 rme_advanced killed at the 4.5 GB cap while remote-host was loaded; standalone peak 3.3 GB); top peaks 4.4 GB (2017/04 rme_basic: MEP plans ~3.8 GB each, per view). dev: above-cut rule for framing / columns / rebar / foundations / connections / floors (c3-annot data).
- 2026-10-17 MEP plan peak (2017 rme_basic 378466, 3.9 GB) is cumulative, not one spike: Doc + visibility bbox walk ~1.5 GB, tessellation ~2.5 GB, whole-file params extract (filters) +0.8 GB, hlr_raster +0.5 GB. Under the 4.5 GB cap; no single allocator to cut (tools/view_peak_where.py).
- 2026-10-17 golden regress9 (annot head after merge dev): all 10 views within +-0.7 of regress8 (Residential first floor 92.9, 36 93.5, Typical Wall Section 85.9, rst Level 1 93.3).
- 2026-10-17 Snowdon Facades DXF sweep cannot run on remote-host under the 3 GB cap (the scope is killed at view 3, 1389016); needs a remote-host job (h1run, 9 GB slice) if wanted. Facades has no oracle element list either.
- 2026-10-17 planting (-2001360) family curves with flags 0x1088004 gated in plans: Residential site plan recall .993 -> .890 (the outline shares the flag): not usable.
- 2026-10-17 planting: dropping the 2-point straight lines (the 'diameters') of flags 0x1088004 also costs recall (.993 -> .912): Revit draws some of them; not usable.
- 2026-10-17 planting diameters dropped (2-point lines whose interior passes the symbol centre); the earlier 'drop all 2-point lines' failed because the spokes start at the centre and are drawn.
- 2026-10-17 Residential site plan: remaining unmatched = topography subregion outlines, basement stairs 366293 (109 ft, depth -8), railings; below-range stair exception is not the cause (no change when switched off).
- 2026-10-17 stairs symbol occluded by floors above (stair wholly below the cut).
- 2026-10-17 rst Foundation plan rebar close look (x 58..76 overlay): Revit draws the longitudinal bars and dots (vertical bars seen end-on, stirrup legs) while we also draw the cross lines between them (hoop / hook legs lying below the cut, ~80 sets at x 62-72 fully unmatched, the same-z sets at x -37 matched). Revit seems to draw only parts of a set (bars crossing the cut as dots + longitudinal bars), per-bar not per-set; per-curve rules tried earlier lose recall: needs the bar-level view flags (unknown).

## 2026-10-17 (c3-sheets, claude3 takeover)
- Task C re-measured: Snowdon Structural L2 (124194) now renders grids 1-9 / A-E with bubbles at the Revit ends, tags, joist notes, spot elevations; DXF P/R vs Revit: symbolic .966, annotation .904, datum/cut/projection 1.0 (tools/compare_dxf.py --register). The screenshot in ~/demo-state/dir/img/sheet_L2_rvt_viewer.png is from an older build.
- Cover sheet S000 (Snowdon): sheet-index table fits and overlaps nothing (schedule fit change). NOTE: schedule.py IS in the cache key (code_version hashes every rvtsheets/*.py except NOT_DRAWING), so the schedule change needs a warm; the server serves the stale master cache until then (by design).
- Warm of the 5 demo files from dev queued on remote-host (out/c5/warm_h1w.log); release = merge dev into master + smoke + snowdon_l2_check + tag after it finishes.
- Items (1) warm/READY/cache.json/badge/prefetch, (4) PDF, (5) present mode (p, arrows, index with thumbnails) already exist in the tree.
- 2026-10-17 (c3-sheets) SpanDirectionSymbol: the 8 family lines tagged 11..18 (flags 0xE0) are margin marks Revit does not draw (the ladder-like shapes beside '2VLI-6"'). Skipped (RVT_SPAN_TAGS=0 restores). Snowdon DXF annotation precision L2 .904 -> .998, L1 .706 -> .986, recall unchanged (.985 / .934). Key changed (annot.py): needs warm + release.
- 2026-10-17 (c3-sheets) rebar is not drawn in elevation views (kind section, view_type -1; RVT_ELEV_REBAR=1 restores): Revit's DXFs of elevations carry none. DXF precision (recall): Snowdon East .729 -> .799 (.959), rst basic South .706 -> .909 (.969 -> .970... recall .9703 -> .9689 w/ vs w/o: equal), rst East .671 -> .820 (.913 vs .878). Sections / plans unchanged.
- 2026-10-17 (c3-sheets) section marker listing in section/elevation views: the plane-vs-extent test now has a 9.5 ft tolerance for ALL section-like views (was: strict for sections, none at all for elevations). Evidence (Revit lists): listed at 6.8 / 8.3 ft outside the extent (Residential east / west / north / south, Snowdon 'Longitudinal'), not listed at 10.9 ft (Snowdon Cross Section) or 100+ ft (Snowdon East/West/North/South 'Sawtooth Perpendicular': our drawing had 2 extra heads). Element sets: Snowdon section P .9745 -> .9751 (fp 188 -> 183), Residential unchanged. RVT_SECTION_TOL overrides.
- 2026-10-17 (c3-sheets) Commercial detail 3 (Typ. Parapet 196813) brick layer: the material has cut pattern 'Diagonal up' + surface pattern 'Brick' (model pattern, target 1, courses 0.2222 ft, head joints every 0.333 ft staggered); the view switches the cut foreground off so Revit shows Brick (+ the diagonal). Our Brick phase was anchored at the view origin: head joint ticks sat mid-layer (0.15 ft of 0.302). Now model patterns are anchored at the world origin (patterns.WORLD_UV, RVT_PAT_ORIGIN=0 off) and, inside a wall layer strip, start at the layer face along the wall normal (patterns.ANCHOR, RVT_PAT_ANCHOR=0 off): stacked course rectangles with no head joints, like Revit. DXF numbers unchanged (.970 / .875; the DXF carries no patterns). Not yet done from the report: Revit's diagonal hatch is clipped per brick, white notches on the layer edges, thin dashed lines (detail 2), schedule borders (b), CMU/rubble fills (c).

## 2026-10-17 (c3-vg, claude3) V/G pipeline, first increment (branch vg)
- New package rvtsheets/vg/ (template.py TPLCTL stage, groups.py, resolve.py), tests/test_vg.py, tools/vg_report.py, VG-PIPELINE.md. Resolution report resolve_view(): per element final override stack with source per member (category/filter/phase/element) + resolved proj/cut line style, halftone, transparency.
- Template: controlled = applicable minus m_nonPropagatedTemplateParamIds (= Revit TPLCTL noncontrolled). Applying a template copies its settings into the view, so stored values are the effective ones (verified on 6 files); Visibility.effective copies only controlled groups.
- check_settings: Revit's GetFilters() is id-ascending, not UI order; compared by id: filters same set 54/54, visible 316/316, overrides 316/316 (Snowdon).
- Element-set precision (check_elements, recall ~unchanged): design options primary = DesignOptionSet.m_mainDesignOption (rst_basic .9735 -> .9758, per-view option choice decoded: view['design_options']); sections/elevations list only datums perpendicular to the view and, with an active crop, only where the plane's projection meets the crop (Snowdon .9845 -> .9907, rst_basic -> .9857, Commercial .8198 -> .8731); reference planes with record designOptionId -4 unlisted (Commercial -> .9391, Residential .8665 -> .9021); curtain grid lines only with their host wall (Commercial -> .9577, R .9895 -> .9887).
- Not available in corpus: worksets (no WorksetVisibility settings in any sample; none of the samples is workshared in the stored settings), link target files (rst_basic links rac_basic_sample_project.rvt, not in corpus), design-option view choices. Oracle scenes requested in NEEDS-FROM-ORACLE.md (c3-writer).
- View records hold unexploited V/G data: m_pRvtLinkOverrides (12 rst_basic views, 9 rst_advanced), m_pHideElementsMgr (Commercial 1 view), m_oWorksetVisibilityViewSettings, draw-filter classes Partition/Phasing/DesignOption/RvtLink/HideElements.

## 2026-10-17 (c1-detail, branch detail) detail view fidelity, Commercial sheet A-04
- Surface patterns of a section view are cut off at the cut plane (face parts in front of it are not drawn): the Canopy roof no longer shows vertical hatch lines over its cut region (Revit: white with outline).
- Structural column subcategory -2001335 (thick centre line) is not drawn in section/detail views (view_type != -1); Revit's DXF S-COLS has only the edge pair (RVT_COLLOC=0 restores).
- Wall cuts delivered as several open chains (solid missing faces) are polygonized into one region in detail views (scale <= 24, RVT_CUTPOLY=0 off): the CMU wall of 'Typ. Wall at Grade' now gets its Diagonal crosshatch (cut pattern) and layer strips.
- Joined cut regions in sections: a wall's cut region removes floor / foundation sweep / pad / topography outlines and hatch inside it (RVT_WALLWINS=0 off).
- Model patterns (Brick courses, target 1) in wall layer strips are drawn at the category cut line weight, like Revit's bold brick outlines (RVT_MODELPAT_W=0 off).
- Schedules: m_outlineGridCategoryId line style for the outer border, medium grid style for title/header lines (RVT_SCHED_OUTLINE=0 off).
- DXF P/R (tools/compare_dxf.py --register) before -> after: Commercial Wall at Grade 196826 P .782 -> .930, R .823 -> .997; Canopy 195606 P .897 -> .911; Wall Section 195581 P .832 -> .842, R .957 -> .969; rst Cross Section 1214432 P .877 -> .895; others unchanged (Parapet .970/.875, Residential 228085 .772/.865).
- Open (reader): wall 179615/179262 below the canopy slab runs to -5.5 ft in our section but Revit has no wall under the slab (join with the floor not applied); door schedule 101A-D Height/Width read as blank / 0'-0" (Revit 8'-0" / 2'-10 3/4").
- 2026-10-17 (c1-detail) drafting views (no model solids) returned before the stored draw order was applied: masking regions (break lines) painted first and hid nothing. Draw order now applied via _apply_draw_order at the early returns. DXF P/R: Residential 'at grade' 258720 P .838 -> .9999 (R .989 -> .963), Residential drafting 246869 P .809 -> 1.0 (R 1.0); rst drafting views unchanged. Stipple dots (zero-length dashes) drawn 0.15 mm long (patterns.DOT_MM).
- 2026-10-17 (c1-detail) DXF sweep of the 42 section/drafting views of the four 2020 files (detail head 7edba15). Weakest (P/R): Residential building section 228085 .77/.87, Commercial Restroom Elevation A 196766 .85/.84, rst Wall Roof Connection 1253612 .72/.98, rst elevations 8176 .82/.88, 8157 .80/.91, 8237 .83/.90, Commercial Building Section 173631 .93/.77, Residential typ. window 236726 .74/1.0 (extra: projection edges of walls 206435/146663/146477 seen through the window opening, depth -5..-14 behind the cut: Revit draws none; not resolved, ambiguous whether Revit hides them or they sit outside its far clip).
