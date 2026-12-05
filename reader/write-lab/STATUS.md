# Oracle / rosetta / writer status (session 181) - updated 2026-10-12 04:40
Years: Revit oracle runs available for 2020, 2024, 2026 (add-ins installed for 2021/22/23/25 but Revit start failed; parked). All Stage-B (writer) work is 2024 only.

| class (ACCEPTANCE.md list) | gt_geom corpus export | rosetta (base+variant) | writer-built (own bytes, passes full protocol, 2024) |
|---|---|---|---|
| walls straight | yes (2024 ds0/kwalls/construction/precast, 2020 x3, 2026 x2) | wall_types, wall_win*, walls_open_k (queued) | YES (fitted, any level) ; openings NOT cut |
| walls curved/profile-edited | - | wall_curved, wall_profile | no |
| floors | same | floors12, floors_lv | YES rectangles W>=D, any level |
| roofs/ceilings | - | roof_ceiling (retry from Default_M_ENU queued; template had no RoofType) | no |
| columns | same | cols_lv, house | YES any level pair, level refs |
| beams/framing | - | prof_structural_framing | no |
| doors/windows | same | house, hosted_lv, wall_win*, all_types, types_door_window, walls_open_k/k2/geom | 7 door types + simple window types YES; windows on upper levels YES (uncut); wall CUT YES only for 60ft +x level-1 walls with 1-4 windows (one 4-window case still corrupt: open3 sweep running) |
| stairs/railings | - | stair_run, railing, prof_railing_handrail | no |
| curtain walls | - | prof_curtain_mullion (retry queued) | no |
| rooms | ROOM/ROOMBOUND rows | room, rooms_lv | writer clones rejected by Revit (area 0); rooms via Revit finishing pass (flagged) |
| topography | - | topography | no |
| family generative forms | - | fam_extrusion_arc, cone, sphere, torus, voidcut, sketch_profile_spline; blend, sweep, swept blend, revolve, voids DONE 2026-10-14 (2024+2026; see LOG.md 10-14: blend needs the top profile at its own z, sweep needs a vertical sketch plane) | n/a |
| profiles (framing, mullion, sweep/reveal, handrail, sketch) | profile rows in every TSV (PROFCURVE/PROFPARAM) | prof_* | n/a |
| text notes | - | house | YES variable length |
| views (plan) | - | view_sheet | YES (10-element group), named, per level |
| sheets | - | view_sheet | YES (6-element group + title block), no viewport placed |
| parameters | PSHARED/PINST rows | params_wall | Mark/Comments strings YES; shared/project parameters of all 5 storage types (text,int,number,length,yes/no) defined + values on walls: YES (params2 PASS) |
| levels/grids | - | grid_level | levels YES; grids NO |
| MEP, masses, ramps, groups, worksets, design options, linked models | - | - | NOT STARTED |
