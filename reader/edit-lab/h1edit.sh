#!/bin/bash
# h1edit.sh YEAR SRC DST op...  : run rvtedit.py on remote-host (corpus has the same paths there), pull DST back to remote-host (needs ~4 GB, remote-host is memory-short)
# env passes through: PART, NOREG, TRIP, YEAR
Y=$1; SRC=$2; DST=$3; shift 3; N=h1e_$(basename $DST .rvt)_$$
cd ~/rvt-research/edit-lab
ssh remote-host 'mkdir -p ~/rvt-research/edit-lab/work'
for t in $(seq 1 240); do out=$(~/.local/share/offload/h1run run $N --env rvt --dir ~/rvt-research/edit-lab -- env YEAR=$Y PART=${PART:-} NOREG=${NOREG:-} TRIP=${TRIP:-} SRCPART=${SRCPART:-} HDR_SKIP=${HDR_SKIP:-} REC_SKIP=${REC_SKIP:-} ITEM_SKIP=${ITEM_SKIP:-} BREP=${BREP:-0} AABB_BELOW=${AABB_BELOW:-200} python3 rvtedit.py $SRC $DST "$@" 2>&1 | tail -1); case "$out" in started*) echo $out; break;; esac; sleep 30; done
until [ "$(ssh remote-host "systemctl --user is-active h1-$N" 2>/dev/null)" != "active" ]; do sleep 10; done
scp -q remote-host:rvt-research/edit-lab/$DST $DST && ssh remote-host "tail -3 ~/offload/$N.log"
