#!/usr/bin/env python3
"""vm_restart.py MEM : under the FIFO vm.lock, gracefully stop the overlay CI VM (CID 30) and start it with MEM (e.g. 10G), wait until the guest answers. Used to test whether guest RAM causes the random Revit kills."""
import sys,os,time,subprocess; WL=os.path.expanduser('~/rvt-research/write-lab'); sys.path.insert(0,WL+'/campaign')
import guest
mem=sys.argv[1]; RD='/srv/vm/win/runs/20261011-194452'
with guest.vmlock():
    try: print(guest.script('Get-Process Revit* -ErrorAction SilentlyContinue | Stop-Process -Force; Stop-Computer -Force',30))
    except Exception as e: print('shutdown cmd',str(e)[:80])
    for i in range(30):
        if subprocess.run(['pgrep','-f','name ci-20261011-194452'],capture_output=True).returncode: break
        time.sleep(5)
    else:
        pid=subprocess.run(['pgrep','-f','name ci-20261011-194452'],capture_output=True,text=True).stdout.split()[0]; os.kill(int(pid),15); time.sleep(20)
    subprocess.Popen('cd %s && VM_DIR=/srv/vm/win NAME=ci-20261011-194452 CID=30 GPU=0 BALLOON=1 MEM=%s SMP=4 IMG=runs/20261011-194452/disk.qcow2 nohup bash start-vm.sh >/tmp/vmstart.log 2>&1 &'%(RD,mem),shell=True)
    for i in range(60):
        time.sleep(10)
        try:
            o=guest.script(r'Get-CimInstance Win32_OperatingSystem | % { "up RAM total MB "+[int]($_.TotalVisibleMemorySize/1024)+" free "+[int]($_.FreePhysicalMemory/1024) }',30)
            if 'up RAM' in o: print(o.strip()); break
        except Exception: pass
    else: print('guest did not come back')
