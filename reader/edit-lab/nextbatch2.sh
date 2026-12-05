cd ~/rvt-research/edit-lab
while pgrep -f nextbatch.sh >/dev/null; do sleep 20; done
for i in $(seq 1 200); do m=$(ssh remote-host "grep MemAvailable /proc/meminfo" | awk '{print $2}'); [ "$m" -gt 11000000 ] && break; sleep 30; done
S6=~/rvt-research/corpus/2026/56_Snowdon_Towers_Sample_Electrical.rvt
TRIP=same PART=Partitions/39 ./h1edit.sh 2026 $S6 work/e1.rvt cp:1730359:7:0 > work/e1.log 2>&1
python3 oracle.py 2026 work/e1.rvt e1 rb_e.cs > work/e1.out 2>&1
