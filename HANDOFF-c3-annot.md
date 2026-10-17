# HANDOFF c3-annot (2026-10-17, claude3)
Worktree ~/src/rvt-sheets-annot, branch annot (merge dev in regularly; NEVER edit ~/src/rvt-sheets-dev). Everything below is committed; ask c5-sheets (tmux) to merge annot into dev.

## Done this session (all measured vs Revit DXF exports with tools/compare_dxf.py / dxf_overlay.py / unm_dxf.py; details in PROGRESS.md end)
wall layer exterior side from the location line; surface pattern when the view switches the cut pattern off; elbow tag leaders (m_elbowOffset) + column tag target at the top; sections/elevations draw only datum planes perpendicular to the view; roof/floor layer lines on chevron cuts; topography silhouette edges in elevations; AngularDim; span direction symbols / BeamSystemTag from m_actualSymbolId; foundation slabs within 12 ft below the cut unobscured in plans; framing under floors occluded in non-structural plans; section marker viewerFlags rule.
Sweeps: tools/dxf_all.sh OUT.tsv (87 views of the three 2020 samples, 10 min remote-host, run with the venv python on PATH); Snowdon Structural: scratchpad snw.sh pattern (compare_dxf per view; the loop died at view 27 = 600158, investigate / skip). Baselines: out/annot/dxf_all6.tsv, snw_old.tsv / snw_new.tsv.

## Added after the first handoff text (same day)
cut-profile nodes follow the cut plane (steel columns), hidden-line gate for framing / generic models in plans and sections (display.m_showHiddenLinesVal), scope boxes not drawn, above-cut framing dropped in every plan discipline, dims below the plan range dropped (Residential 382006), witness gap per reference (m_gapToElt), AngularDim, span direction / beam system tags from m_actualSymbolId. Data for a visibility.elements rule (above-cut elements) is in NEEDS-FROM-SHEETS.md. Golden regress9.txt and sweeps dxf_all8.tsv are the latest baselines.

## Open (ranked by measured gap)
1. Snowdon elevations East/West/North/South DXF precision .70-.79: family 'symbolic' lines (precision .45): columns 182/409 unmatched, SWall projection 166/187; tried flag-bit filters on family curves (0x80000 / 0x1000000 / 0x200) in Residential sections: no clean separator.
2. L1_43_High 579516 / 582458 (P .68): joists under floor 670327 still drawn, occluder variants fail.
3. Plan rebar visibility (rst basic Level 2 / Ref Beam system draw thousands of bars Revit omits): per-view rebar visibility state not found (PROGRESS has the facts).
4. Section marker line ends in plans (ink extents +- 1.15 ft fits 3 of 5 points), Residential 228085 near-clip in-front elements acting as occluders, Commercial 196826, RadialDim (Snowdon L3 TOS), kitchen counter speckle, window sash parametric geometry (Residential typ. window 236726).
5. Always: tools/snowdon_l2_check.py must print ALL OK; rerun dxf_all sweep after changes to occlusion / visibility.
