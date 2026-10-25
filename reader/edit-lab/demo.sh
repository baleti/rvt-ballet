#!/bin/bash
# demo.sh : offline editing showcase (no Revit): edit a copy of the Structural sample, render the sheets with rvt-sheets.
# usage: ./demo.sh [out.rvt]   (about 2 min on remote-host, capped); result files in work/demo.*
cd ~/rvt-research/edit-lab; C=~/rvt-research/corpus; OUT=${1:-work/demo.rvt}
CAP="systemd-run --user --scope -q -p MemoryMax=3G -p MemorySwapMax=0 nice -n 19"
# new wall, rotated + moved column, new tag + text note, new view + sheet + viewport with crop, sheet number/name
$CAP python3 rvtedit.py $C/2024/43_Snowdon_Towers_Sample_Structural.rvt $OUT \
  rot:606069:30 mv:606163:3:2 at:866623:585174:3:2 tn:921493:0.3:1.2:"Edited offline - no Revit" \
  av:581543:EditLabPlan as:779980:S900:EditLabSheet pv:871889:@:@ crop:581553:-60:-30:40:30 | tail -2
$CAP ~/src/rvt-sheets/rvt-sheets pdf $OUT ${OUT%.rvt}.pdf S900 | tail -1
pdftoppm -r 60 -png ${OUT%.rvt}.pdf ${OUT%.rvt}
ls ${OUT%.rvt}*
