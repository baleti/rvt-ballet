cd ~/rvt-research/edit-lab
while pgrep -f nextbatch2.sh >/dev/null; do sleep 20; done
for i in $(seq 1 200); do m=$(ssh remote-host "grep MemAvailable /proc/meminfo" | awk '{print $2}'); [ "$m" -gt 11000000 ] && break; sleep 30; done
S6=~/rvt-research/corpus/2026/55_Snowdon_Towers_Sample_Structural.rvt
./h1edit.sh 2026 $S6 work/w3_26.rvt aw:-250:-100:-240:-88:12:618131:-5.9166666666674459:40821:0:585174:0.8333333333333333 aw:-250:-130:-220:-130:9:618131:-5.9166666666674459:732:0:585174:0.6666666666666666 aw:-300:-100:-300:-60:15:618131:-5.9166666666674459:746:0:585174:1.0 > work/w3_26.log 2>&1
python3 oracle.py 2026 work/w3_26.rvt w3_26 rb_w3_26.cs --audit > work/w3_26.out 2>&1
