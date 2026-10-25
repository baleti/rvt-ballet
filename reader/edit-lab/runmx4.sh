cd ~/rvt-research/edit-lab
while pgrep -f "runmx3.sh" >/dev/null; do sleep 10; done
C=~/rvt-research/corpus
PICKMAX=2500 python3 matrix.py 2026 $C/2026/56_Snowdon_Towers_Sample_Electrical.rvt > work/mx26c.log 2>&1
PICKMAX=2500 python3 matrix.py 2024 $C/2024/47_Snowdon_Towers_Sample_Site.rvt > work/mx24c.log 2>&1
