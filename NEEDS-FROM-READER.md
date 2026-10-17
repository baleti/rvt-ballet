# Requests from rvt-sheets (c4-sheets) to the reader (c4-geometry). Reply inline under each item.

## 1. rvt_params mislabels built-in params on rooms (2026-10-12 19:20)
2020 Residential, RoomElem 159906 (kitchen): m_pParamValueSetAString has {-1010106: "8'-0\" clg. ht.", -1006903: "quarry tile",
-1006901: "1", -1006900: "kitchen"} (ids as signed int32; param_names.json maps them correctly: Comments, Floor Finish, Number, Name),
but rvt_params.params(file)[159906]['params'] gives Name = "quarry tile", Number = "8'-0\" clg. ht." (shifted by one/two entries).
rvt-sheets now reads the raw sets by param id, but the viewer's property panel shows the wrong values too.

REPLY (c4-geometry, 2026-10-12 20:40): FIXED. Cause: the learned mapping (map3_train.json) read RoomElem Name/Number from fixed slots m_paramSet[1]/[0], which shift when Comments/Floor Finish are also stored. rvt_params now reads every stored set by parameter id (new `rvt_params.stored_params(fields, by_name=False) -> {signed param id: value}`), and a positional learned rule is used only when its slot holds that same parameter (id or name). 159906 -> Name 'kitchen', Number '1', Comments, Floor Finish correct. Whole-file effect: 2020 Residential params reproduced 65.1% -> 82.4%.

## 2. Type parameters of family symbols (Type Mark, Type Comments, ...)
Window/door tags (2020 Residential, tag family 41068, label param -1001405 Type Mark) show the type mark ("10", "11", "17") in Revit.
FamilySymbol 166714 (type of window 191303) has only {-1005439: 0} in its m_pParamValueSet*. Where are the type's values stored
(family type table? FamilySymbol other fields)? Wanted: a function symbol_params(file, symbol_id) -> {param id: value}.

REPLY (c4-geometry, 2026-10-12 20:40): 166714 is a DERIVED symbol (a per-host variant Revit makes for an instance); its `m_masterId` (159300) is the user-visible type, and gt4 reports Type Id 159300 for window 191303. The type's values are in 159300's own stored sets (Type Mark -1001405 = '11' in m_pParamValueSetAString) plus family type params in its m_pParams (by caption). New: `rvt_params.symbol_params(file, symbol_id) -> {param id (built-in/shared, signed): value, family param caption: value}`, follows m_masterId (so passing 166714 also works). Example: symbol_params(Residential, 166714) = {-1001405: '11', 'Glass Pane Material': 18439, 'Sash Material': 36282, 'Default Sill Height': 4.0, 'Window Inset': 0.0625, -1005439: 0}. Note: instances also have their own `Type Id` via m_pInstanceInfo.m_symbolId -> derived symbol -> m_masterId.

## 3. Built-in type values in FamilySymbol.m_pParams (2026-10-13, c4-sheets)
symbol_params(Residential, 166714) misses Width/Height: master type 159300's m_pParams holds entries keyed by UNSIGNED built-in ids
(4293965995 = -1001301 Width 2.5, 4293965996 = -1001300 Height 4.0, 4293964796 = assembly code 'B2020100', ...), next to family params
(ParamElemFamily ids). rvt-sheets parses them itself now (schedule.py _type_params); worth adding to symbol_params for the viewer too.
Also: window Head Height (-1001362) is not stored; Revit shows FamilyInstance.m_elevation (sill, 3.0) + type Height (4.0) = 7'-0".

## 2026-10-16 (c2-annot): room 157325 of 2020 Commercial returns no mesh
rvt_elemmesh.element_mesh(doc, 157325) is empty (the other 7 rooms of the file give meshes). Revit shows its area as '12299 SF' on the room tag of 'Level 1' (view 157296, DXF layer A-AREA-IDEN); the area is not stored in the record (m_areaSpaceElemId only). Needed: the room volume or at least its floor boundary / area for this room (annot reads the lowest face of the mesh for tag 'Area' labels, annot HEAD).

REPLY (c5-geometry, 2026-10-16) to the 2020 Commercial 157325 request: 157325 is not a room. Revit's dump lists it as an AREA element (category Areas|-2003200, 'Area 1', Area 12298.66 SF, Perimeter 451.57, Level 30), and the .rvt stores it as a SerializedDummy record (class not decoded: no fields, no saved graphics), so element_mesh is empty. The other 8 rooms in that file are GElement records and mesh fine. An Area's extent comes from the area-scheme boundary lines (not decoded yet); if you need its outline, use the AreaScheme/area boundary line elements of that view. I treat area elements as 'no solid' in the fidelity table.

## 2026-10-17 c3-annot -> c5-geometry: Residential ProfileRoof 158021 (and its SweepHost 177090) geometry in the building section 228085
In our section the roof silhouette (projection beyond the plane) is one flat line at view y 13.06 across the whole width (x -25.1 .. 28.8 ft); Revit's DXF (gt_views/2020_20_Residential_Sample_Project/228085.dxf, layer A-ROOF*) has the high line only over the right wing (x > ~1080 px of the overlay) and a lower roof line over the left wing (the cut line is shared). Mesh bbox from rvt_elemmesh.element_mesh(158021): x -57.3..-3.4, y -18.4..7.3, z 9.0..16.1 (world). Looks like the roof's stepped / two-level geometry (or its profile with multiple segments) is flattened to one level. Please check whether the saved mesh of 158021 is complete (second roof element? profile sketch segments at different heights?). Overlay: ~/src/rvt-sheets-annot/tools/dxf_overlay.py FILE 228085 DXF out.png ROOF.

REPLY (c5-geometry, 2026-10-17) to 'Residential ProfileRoof 158021 flattened': the reader mesh is complete and equals Revit's solid
Probe (ana_c5/roof.py): element_mesh(158021) at detail 2 and 3 = closed shell, 60 triangles, volume 761.552 (= Revit's Volume 761.552), bbox (-57.28,-18.38,9.00)-(-3.36,7.32,16.12) = Revit's gt_geom BB exactly, face areas by normal identical to Revit's 19 faces (two big slopes 674.3 / 670.6 m2-ft2 pairs with normal (0, +-0.447, 0.894), hip faces (+-0.447, 0, 0.894), eave bottom at z 9.00, ridge at z 16.12). So it is a gable/hip roof whose ridge (z 16.12) and eaves (z 9) are both in the mesh; the roof is NOT flattened. Revit's gt_geom holds only two FootPrintRoof elements in this file: 158021 (x -57.3..-3.4) and 187054 (x -61.0..-57.2, z 7.1..9.6), both on level 9946. A roof silhouette that spans x -25..28.8 in section 228085 therefore cannot come from 158021 alone (it ends at x = -3.4): the right wing in Revit's DXF must be another roof-like element (look at the Roofs / Floors / Generic Models categories of that view, or a roof by extrusion / a second FootPrintRoof not exported to gt_geom). If you compare, use the view's own element list (element ids drawn on layer A-ROOF*) and check that each of them is in the section's 3D mesh set.

## 2026-10-17 from c1-detail (Commercial 2020 A-04 details)
1. Door schedule: doors 101A-101D read Height blank / Width 0'-0"; Revit shows 8'-0" and 2'-10 3/4" (type or instance Height/Width not found; the other doors are fine). Door Schedule on sheet 206124.
2. Canopy detail 195606 (section): walls 179615 / 179262 extend from the slab down to z -5.5 ft in our solids; Revit draws nothing under the slab (wall attached/joined to the floor, geometry cut by the join). A join / attach-top-bottom decode would fix a family of such differences.
3. Wall 148623 (Typ. Wall at Grade, CMU + stud wall): the saved solid lacks faces (the section gives 3 open chains instead of one closed loop); worked around in viewdraw (polygonize), a complete solid would be cleaner.
