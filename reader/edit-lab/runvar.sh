cd ~/rvt-research/edit-lab; S=~/rvt-research/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt
for k in 1 2 4; do
 REC_SKIP=$k systemd-run --user --scope -q -p MemoryMax=3G -p MemorySwapMax=0 nice -n 19 timeout 300 python3 rvtedit.py $S work/rs$k.rvt cl:916133 >/dev/null 2>&1
 python3 oracle.py 2024 work/rs$k.rvt rs$k rb_cl.cs --audit > work/rs$k.out 2>&1
done
