#!/bin/bash
# release_check.sh : the release smoke in ONE remote-host job (remote-host is the user's daily driver, never run this there):
#   ~/.local/share/offload/h1run run NAME --env rvt --dir $PWD -- bash tools/release_check.sh
# smoke of the 5 demo files (cache hits expected after `warm --remote-host`) + snowdon_l2_check; last line 'RELEASE CHECK OK' or 'RELEASE CHECK FAILED'
cd "$(dirname "$0")/.." || exit 1
export SMOKE_SHEETS_ONLY=1      # remote-host has no viewer runtime: the standalone /sheets/ server stage only (the viewer demo command is checked on the demo machine)
C=~/rvt-research/corpus; ok=1
for f in 2020/20_Residential_Sample_Project.rvt 2020/19_Commercial_Sample_Project.rvt 2026/77_Construction-DefaultMetric.rte 2024/43_Snowdon_Towers_Sample_Structural.rvt 2026/58_Snowdon_Towers_Sample_Facades.rvt; do
  r=$(tools/smoke.sh $C/$f 2>&1 | grep -E "FAIL|SMOKE|X-Rvt-Cache: miss" | tr '\n' ' '); echo "$(basename $f): $r"
  case "$r" in *"SMOKE OK"*) ;; *) ok=0;; esac; case "$r" in *miss*) ok=0;; esac
done
python tools/snowdon_l2_check.py 2>&1 | tail -1 | grep -q "ALL OK" && echo "snowdon_l2_check ALL OK" || { echo "snowdon_l2_check FAILED"; ok=0; }
[ $ok = 1 ] && echo "RELEASE CHECK OK" || echo "RELEASE CHECK FAILED"
