cd ~/rvt-research/edit-lab; S=~/rvt-research/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt
for k in 3 10 40; do
 HDR_SKIP=$k REC_SKIP=$k ITEM_SKIP=$k systemd-run --user --scope -q -p MemoryMax=3G -p MemorySwapMax=0 nice -n 19 timeout 300 python3 rvtedit.py $S work/hk$k.rvt cp:1365188:12:0 >/dev/null 2>&1
 python3 oracle.py 2024 work/hk$k.rvt hk$k rb_hv.cs > work/hk$k.out 2>&1
done
