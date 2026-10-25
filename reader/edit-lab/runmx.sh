cd ~/rvt-research/edit-lab
C=~/rvt-research/corpus
python3 matrix.py 2024 $C/2024/44_Snowdon_Towers_Sample_Electrical.rvt $C/2024/45_Snowdon_Towers_Sample_Plumbing.rvt $C/2024/46_Snowdon_Towers_Sample_Facades.rvt $C/2024/47_Snowdon_Towers_Sample_Site.rvt $C/2024/71_Construction-DefaultMetric.rte > work/mx24.log 2>&1
python3 matrix.py 2026 $C/2026/54_Snowdon_Towers_Sample_HVAC.rvt $C/2026/56_Snowdon_Towers_Sample_Electrical.rvt $C/2026/58_Snowdon_Towers_Sample_Facades.rvt $C/2026/59_Snowdon_Towers_Sample_Site.rvt > work/mx26.log 2>&1
