# HANDOFF c8-vg (claude8), 2026-10-20
State: vg = dev merged (25 commits) + design-option evidence; 27 unit tests pass (tests/test_vg.py test_filters test_visibility test_linkdraw). Read HANDOFF-c7-vg.md and the PROGRESS tail first.
Pending: remote-host regress of the merged head (tools/h1dev.sh vg-regress-c8 tools/vg_regress.sh, log in remote-host h1run); expected gate Snowdon P>=.9957 R>=.9988, Commercial .9961/.9983, Residential .9927/.9959, rst_basic .9953/.9994. Only then ask c8-sheets to merge vg.
Oracle-gated: nested links, custom link mode, detail level / display model (NEEDS-FROM-ORACLE.md round 2 items 2,3; no c8-writer tmux session existed at 2026-10-20 21:40). Design option alternative display: UI-only.
