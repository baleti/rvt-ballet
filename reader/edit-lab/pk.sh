cd ~/rvt-research/edit-lab
python3 ../write-lab/tools/pickwalls.py 2024 ~/rvt-research/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt work/pick_orig.tsv > work/pk_orig.log 2>&1
python3 ../write-lab/tools/pickwalls.py 2024 work/t24.rvt work/pick_t24.tsv > work/pk_t24.log 2>&1
