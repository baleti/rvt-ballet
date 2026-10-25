cd ~/rvt-research/edit-lab
S6=~/rvt-research/corpus/2026/56_Snowdon_Towers_Sample_Electrical.rvt
SRCPART=Partitions/39 PART=Partitions/41 ./h1edit.sh 2026 $S6 work/e3.rvt cp:1730359:7:0 > work/e3.log 2>&1
python3 oracle.py 2026 work/e3.rvt e3 rb_e.cs > work/e3.out 2>&1
