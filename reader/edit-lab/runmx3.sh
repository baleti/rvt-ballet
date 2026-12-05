cd ~/rvt-research/edit-lab
C=~/rvt-research/corpus
python3 matrix.py 2024 $C/2024/45_Snowdon_Towers_Sample_Plumbing.rvt $C/2024/46_Snowdon_Towers_Sample_Facades.rvt $C/2024/47_Snowdon_Towers_Sample_Site.rvt > work/mx24b.log 2>&1
python3 matrix.py 2026 $C/2026/56_Snowdon_Towers_Sample_Electrical.rvt $C/2026/58_Snowdon_Towers_Sample_Facades.rvt $C/2026/59_Snowdon_Towers_Sample_Site.rvt > work/mx26b.log 2>&1
