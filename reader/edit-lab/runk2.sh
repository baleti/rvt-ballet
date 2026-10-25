cd ~/rvt-research/edit-lab; S=~/rvt-research/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt
while pgrep -f runk.sh >/dev/null; do sleep 5; done
NOREG=1 systemd-run --user --scope -q -p MemoryMax=3G -p MemorySwapMax=0 nice -n 19 timeout 300 python3 rvtedit.py $S work/hn.rvt cp:1365188:12:0 >/dev/null 2>&1
python3 oracle.py 2024 work/hn.rvt hn rb_hv.cs > work/hn.out 2>&1
