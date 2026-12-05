# HANDOFF c8-vg (claude8 takeover, 2026-10-22)
State: branch vg = dev merged (e8ca17f) + small commits; 225 V/G unit tests pass. V/G rows needing UI-made Revit scenes stay open (NEEDS-FROM-ORACLE.md rounds 3-4; remote-host VMs were down).
Launch pitfall: h1run does not sync worktrees; use tools/h1dev.sh NAME CMD (retries on the gate). compare_dxf is blocked on remote-host.
Findings: RVT_PLAN_ROOFPAT A/B neutral (stay off); structural loads (AreaLoad/LineLoad) undrawn, rst_basic only (FEATURE-AUDIT row).
IN FLIGHT: Residential attic 9948 L-PLNT recall .81: 3 tall planting instances (230166/230192/230216) lose 110 of 115 symbol lines to the 'family_lines_above_cut' rule (viewdraw.py ~643, curve flags 0x80000, z above cut 13 ft; the rule was made for door heads). Fix = exempt Planting (-2001360), switch RVT_PLANT_ABOVE, DEFAULT OFF (untested). remote-host job plantab (tools/h1_plantab.sh, out/c10/plant0.tsv vs plant1.tsv, ~40 min, log ~/offload/plantab.log): if no view loses P/R and Residential attic/first floor L-PLNT gain, flip default to '1', run vg regress gate + smoke, tell c8-sheets to merge.
Probes added: tools/{load_prims,noprim_elems,walk_probe,plant_probe,occ_probe}.py.
