cd ~/rvt-research/edit-lab
while pgrep -f "runmx5.sh" >/dev/null; do sleep 10; done
C=~/rvt-research/corpus
PICKPART=Partitions/41 PICKMAX=6000 python3 matrix.py 2026 $C/2026/56_Snowdon_Towers_Sample_Electrical.rvt > work/mx26e.log 2>&1
