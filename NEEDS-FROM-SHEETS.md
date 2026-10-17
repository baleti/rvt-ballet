
## 2026-10-17 c3-annot -> c5-sheets: visibility.elements rule for plans (element-list precision)
Elements wholly above a plan view's cut plane (bbox bottom > cut + 0.01), per category, over every plan with an oracle list (Snowdon Structural, Residential, Commercial, rst basic): in Revit's collector list vs predicted:
 structural framing -2001320: 468 predicted, 0 in Revit's list (Snowdon 277 + rst 191)
 structural columns -2001330: 48 predicted, 0 in the list; rebar -2009000: 30, 0; foundations -2001300: 6, 0; connections -2009030: 16, 0
 walls -2000011: 32 predicted, 11 in the list (mixed: Commercial 9 TP) ; floors -2000032: 12 predicted, 0 in the list (Snowdon 6 + Residential 5 + rst 1)
So dropping framing / columns / rebar / foundations / connections / floors wholly above the cut from visibility.elements is safe on all four files (draw-time rules already hide framing above the cut in annot). Walls need more care.
