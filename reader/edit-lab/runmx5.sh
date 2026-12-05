cd ~/rvt-research/edit-lab
while pgrep -f "runmx4.sh" >/dev/null; do sleep 10; done
C=~/rvt-research/corpus
PICKMAX=2500 python3 matrix.py 2024 $C/2024/46_Snowdon_Towers_Sample_Facades.rvt > work/mx24d.log 2>&1
PICKMAX=2500 python3 matrix.py 2026 $C/2026/58_Snowdon_Towers_Sample_Facades.rvt $C/2026/59_Snowdon_Towers_Sample_Site.rvt > work/mx26d.log 2>&1
