#!/usr/bin/env python3
"""oracle/projload.py YEAR PROJECT.rvt RFA_DIR OUT_DIR : open the project in Revit YEAR, LoadFamily every rfa, SaveAs, reopen, compare element counts per class -> OUT_DIR/projload.tsv"""
import sys, os, re, shutil, glob
WL = os.path.expanduser('~/rvt-research/write-lab'); sys.path.insert(0, WL + '/campaign')
import guest
year, proj, src, od = int(sys.argv[1]), os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3]), os.path.abspath(sys.argv[4])
tag = 'pl_' + re.sub(r'\W', '_', os.path.basename(src.rstrip('/')))[:30]
files = sorted(glob.glob(os.path.join(src, '*.rfa')))
cs = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'projload.cs')).read().replace('__DIR__', 'C:/wl/in_' + tag).replace('__TAG__', tag)
with guest.vmlock():
    guest.script("Remove-Item -Recurse -Force C:/wl/in_%s -ErrorAction SilentlyContinue; New-Item -ItemType Directory -Force C:/wl/in_%s | Out-Null" % (tag, tag))
    guest.put(proj, 'C:/wl/in_%s/proj.rvt' % tag)
    for f in files: guest.put(f, 'C:/wl/in_%s/%s' % (tag, os.path.basename(f)))
    guest.script("Remove-Item -Recurse -Force C:/wl/out/%s -ErrorAction SilentlyContinue" % tag)
    p = guest.fresh(year)
    if p is None: sys.exit('projload: no Revit %d port; nothing verified' % year)
    o = guest.run_job(year, p, cs, tag, 2400); print(len(files), 'rfa', o[-300:].replace('\n', ' '))
    shutil.rmtree(od, ignore_errors=True); os.makedirs(os.path.dirname(od), exist_ok=True); guest.get('C:/wl/out/' + tag, od); guest.down(year)
