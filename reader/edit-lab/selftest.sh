#!/bin/bash
# selftest.sh : offline (no VM, ~1 min, <1 GB) regression on the small Construction template: multi-edit on one record + invariants (vcheck: only 'seed records altered' is expected)
cd ~/rvt-research/edit-lab; S=~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte
nice -n 19 python3 rvtedit.py $S work/self1.rvt rl:355:"Level 1":"Ground floor (renamed)" rv:356:"Level 1":"Ground floor plan (renamed)" fld:356:DBView.m_scale:0.020833333333333332:d | tail -1
nice -n 19 python3 ../write-lab/vcheck.py work/self1.rvt --seed $S 2>&1 | grep -E "FAIL|RESULT"
# add wall into the template (type 1740 = the writer's own template type, so no width rescale needed)
NOREG=1 nice -n 19 python3 rvtedit.py $S work/self2.rvt aw:10:10:30:10:10:355:0.0:1740:7019:1740 | tail -1
nice -n 19 python3 ../write-lab/vcheck.py work/self2.rvt --seed $S 2>&1 | grep -E "FAIL|new elements|RESULT"
