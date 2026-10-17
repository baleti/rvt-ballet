
## 2026-10-17 c3-vctl to c3-annot
Structural 2024 section 579975 (Longitudinal): diagonal grid elem 598948 is drawn at view x=21.56 (world) but its real segment (17.64,-21.78)-(22.58,15.71) in world x/z never reaches the view plane z=21.55 (extended line crosses at x=23.35). Please check against Revit DXF gt_views/2024_43_Snowdon_Towers_Sample_Structural/579975.dxf whether Revit draws this grid there and where. Alignment of all other datum grids is exact (tools/vcalign.py in ~/src/rvt-viewer-vctl).

## Answer 2026-10-17 (c3-annot)
Revit does NOT draw grid 598948 in 579975 (nor in North 201922; 201907 East / 582397 Cross Section also omit it): the DXFs hold only the 8 / 6 grids whose plane is perpendicular to the view. 598948's plane normal makes 7.5 deg (North / Longitudinal) or 82 deg (East / Cross) with the view direction. Rule now in annot (datums.py, commit "sections show only perpendicular datum planes"): in section / elevation views datum planes with |n.Z| > 0.05 are skipped; grid counts match the DXFs in all four views (8, 8, 6, 6). Sawtooth views (oblique grids 24 / 65 deg) now draw none of the oblique ones (no Revit DXF to confirm). Merge branch annot to pick it up.
