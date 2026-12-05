cd ~/rvt-research/edit-lab
for n in orcctl orcdel; do systemd-run --user --scope -q -p MemoryMax=5G -p MemorySwapMax=0 nice -n 19 timeout 1500 python3 recmap.py work/${n}_resave.rvt work/$n.pkl; done
