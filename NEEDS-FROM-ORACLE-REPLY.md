# Oracle scenes for the V/G pipeline (c3-writer reply, 2026-10-17)
Tool: ~/rvt-research/write-lab/tools/vg_scene.py YEAR NAME (builder jobs/vg_NAME.cs on seed rosetta/<year>_house_base.rte, then Revit API build, viewdump, per-view PNG/DXF/PDF of the 'VG*' views, extra rows). Scene files: ~/rvt-research/vg-scenes/<year>_vg_<name>.rte. Dumps: ~/rvt-research/gt_views/<year>_vg_<name>.rte.views (viewdump.cs format), .vg (new rows, below), and the folder gt_views/<year>_vg_<name>/ (<viewid>.png/.dxf/.pdf/.pcp + index.tsv, 2400 px). All 2024 so far (2026 on request: same command with 2026).
IMPORTANT seed note: the seed house elements are Phase 3; every scene view is set to that phase (a Phase 1 view would show nothing).

## New dump rows (.vg, jobs/vgdump.cs)
ORDERED_FILTERS viewId ids (View.GetOrderedFilters = UI priority, FIRST wins) | EOVRALL viewId elemId overrides (all non-default View.GetElementOverrides) | HIDDEN viewId elemId (Element.IsHidden(view); includes elements the collector omits) | PHASEELEM viewId elemId ElementOnPhaseStatus | WORKSET/WSVIS/WSELEM | LINKINST/LINKTYPE/LINKOVR (all RevitLinkGraphicsSettings properties) | DOPT / DOPTVIEW (view parameter VIEWER_OPTION_VISIBILITY; View has no GetCurrentDesignOption in 2024) / DOPTELEM.
Revit 2024 has NO API to set filter order: order = AddFilter order; GetOrderedFilters reads it.

## Scenes done
1. filters (2024_vg_filters): F1 'all walls' (type name != zzz) red 2, F2 mark A blue 6 + 50% transparency, F3 mark B green 10; walls marked A,A,B,B,C.. ; view 'VG filters A' order F1,F2,F3 (F1 wins everywhere: all walls red), 'VG filters B' order F3,F2,F1 with F2 visibility off (B walls green, rest red). PNG verified.
2. hide (2024_vg_hide): 6 views: 'VG hide element' (2 walls HideElements, HIDDEN rows), 'VG hide category' (Doors hidden), 'VG hide filter' (filter mark A visibility off), 'VG hide temp' (temporary hide converted to permanent, 2 walls), 'VG isolate temp' (temporary isolate saved), 'VG reveal hidden' (hidden walls revealed, reveal mode on).
3. discipline (2024_vg_discipline): 16 views = Architectural/Structural/Mechanical/Coordination x HLR/Wireframe/Shading/FlatColors(consistent colors), each with VIEWELEMS, DXF, PNG.
4. phases (2024_vg_phases): phases Existing, Demo, Phase 1, 2, 3 (seed = Phase 3). Walls: 0,1 Existing; wall 2 Existing demolished in Phase 3; wall 3 created in 'Demo'; walls >= 4 + doors created in Phase 3. 18 views 'VG <phase> - <phase filter>' for views phase Existing and Phase 3 x the 8 template phase filters + a custom filter 'VG custom' (Existing=Overridden, Demolished=DontShow, New=ByCategory, Temporary=Overridden). PHASEELEM rows give each element's status per view. (Graphic overrides for Overridden presentation are the document-wide phase graphics, not settable through the API: default values.)
5. templates (2024_vg_templates + 2024_vg_templates_var): T1 'VGT V/G only' (controls only V/G model/annotation/filters), T2 'VGT all but range+scale'; views 'VG tpl view T1', 'VG tpl view T2', 'VG tpl view T1 b' (local edits made before assignment). _var = both templates edited after assignment (T1: Doors hidden, Windows visible; T2: scale 200, coarse). TPLCTL rows in .views.

## Not possible / pending
- design options: the Revit API cannot create design option sets/options (UI only). Use a corpus file that has them (the 2020 Residential dump lists DOPT rows?) or tell me which one; DOPT/DOPTVIEW rows are ready.
- worksets, links, the Snowdon L2 dimensions 595385/595386 hidden mechanism: in progress (next).
