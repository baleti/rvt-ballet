cd ~/rvt-research/edit-lab; C=~/rvt-research/corpus
S4=$C/2024/43_Snowdon_Towers_Sample_Structural.rvt
# builds only (no oracle): h1edit.sh retries until the h1run gate opens
PART=Partitions/39 ./h1edit.sh 2026 work/mp56_mid.rvt work/mp56.rvt mv:1730359:4:2 > work/mp56.log 2>&1
BREP=2 AABB_BELOW=200 ./h1edit.sh 2024 $S4 work/t40.rvt rot:606069:30 > work/t40.log 2>&1
./h1edit.sh 2024 $C/2024/46_Snowdon_Towers_Sample_Facades.rvt work/fac3.rvt cp:1391412:7:0 > work/fac3.log 2>&1
HDR_SKIP=3 REC_SKIP=3 ITEM_SKIP=3 ./h1edit.sh 2024 $C/2024/46_Snowdon_Towers_Sample_Facades.rvt work/fac3b.rvt cp:1391412:7:0 > work/fac3b.log 2>&1
