#!/bin/bash
# vm_watchdog.sh: if the overlay VM guest (CID 30) does not answer gssh 3 times in a row (3 min apart), restart the qemu VM (offline overlay, safe).
RD=/srv/vm/win/runs/20261011-194452; fails=0
while true; do
  if timeout 40 $RD/gssh "echo up" 2>/dev/null | grep -q '^up'; then fails=0; else fails=$((fails+1)); fi
  if [ $fails -ge 3 ]; then
    echo "$(date) guest dead, restarting VM"
    pid=$(pgrep -f "name ci-20261011-194452" | head -1); [ -n "$pid" ] && kill -TERM $pid; sleep 20
    (cd $RD && VM_DIR=/srv/vm/win NAME=ci-20261011-194452 CID=30 GPU=0 BALLOON=1 MEM=10G SMP=4 IMG=runs/20261011-194452/disk.qcow2 nohup bash start-vm.sh >/tmp/vmstart.log 2>&1 &)
    sleep 240; fails=0
  fi
  sleep 180
done
