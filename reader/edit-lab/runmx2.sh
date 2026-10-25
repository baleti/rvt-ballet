cd ~/rvt-research/edit-lab
while pgrep -f "matrix.py 2026" >/dev/null; do sleep 10; done
C=~/rvt-research/corpus
python3 matrix.py 2024 $C/2024/45_Snowdon_Towers_Sample_Plumbing.rvt $C/2024/46_Snowdon_Towers_Sample_Facades.rvt $C/2024/47_Snowdon_Towers_Sample_Site.rvt > work/mx24b.log 2>&1
