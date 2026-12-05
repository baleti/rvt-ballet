cd ~/rvt-research/edit-lab
for i in $(seq 1 120); do m=$(ssh remote-host "grep MemAvailable /proc/meminfo" | awk '{print $2}'); [ "$m" -gt 11000000 ] && break; sleep 30; done
~/.local/share/offload/h1run run pk38 --env rvt --dir ~/rvt-research/edit-lab -- python3 pickpart.py ~/rvt-research/corpus/2026/56_Snowdon_Towers_Sample_Electrical.rvt Partitions/38 20000 > work/pk38.start 2>&1
