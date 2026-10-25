cd ~/rvt-research/edit-lab
for i in $(seq 1 200); do m=$(ssh remote-host "grep MemAvailable /proc/meminfo" | awk '{print $2}'); [ "$m" -gt 11000000 ] && break; sleep 30; done
S=~/rvt-research/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt
./h1edit.sh 2024 $S work/w3.rvt aw:-250:-100:-240:-88:12:618131:-5.9166666666674459:40821:0:585174:0.8333333333333333 aw:-250:-130:-220:-130:9:618131:-5.9166666666674459:732:0:585174:0.6666666666666666 aw:-300:-100:-300:-60:15:618131:-5.9166666666674459:746:0:585174:1.0 > work/w3.log 2>&1
python3 oracle.py 2024 work/w3.rvt w3 rb_w3.cs --audit > work/w3.out 2>&1
