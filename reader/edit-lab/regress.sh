#!/bin/bash
# regress.sh : rebuild the combined edit files for Structural 2024/2026 and verify them in the offline Revit VM (about 10 min when the VM is free)
cd ~/rvt-research/edit-lab; C=~/rvt-research/corpus
OPS="aw:-200:-100:-180:-100:12:618131:-5.9166666666674459:40821:0:585174:0.8333333333333333 cp:606069:15:0 mv:606163:3:2 del:585255,589763,590073,795062,861731,866623,867894,886430 str:576456:1:COMBO"
python3 rvtedit.py $C/2024/43_Snowdon_Towers_Sample_Structural.rvt work/r24.rvt $OPS | tail -1
YEAR=2026 python3 rvtedit.py $C/2026/55_Snowdon_Towers_Sample_Structural.rvt work/r26.rvt $OPS | tail -1
python3 oracle.py 2024 work/r24.rvt r24 <(sed 's/__WALL__/1028040/' rb_all.cs) --audit | grep -E "RB|RESULT"
python3 oracle.py 2026 work/r26.rvt r26 <(sed 's/__WALL__/1037167/' rb_all.cs) --audit | grep -E "RB|RESULT"
