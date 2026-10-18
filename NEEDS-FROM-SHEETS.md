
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
