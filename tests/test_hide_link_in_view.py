#!/usr/bin/env python3
"""tools/rvt_hide_link_in_view.py (lab): on the Autodesk rst_basic 2022 sample, hiding link instance 1250030 in plan view 196649 gives a view record
byte-equal to Revit's own (twin of_hidelk22d, made in the offline Revit 2022 VM); hiding it again and a non-view element are refused with no output."""
import os, sys, subprocess, tempfile
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.expanduser('~/rvt-research/corpus/2022/30_rst_basic_sample_project.rvt'); TW = os.path.expanduser('~/c2x-diff/of_hidelk22d/after.rvt')
if not (os.path.exists(SRC) and os.path.exists(TW)): print('skip'); sys.exit(0)
for p in ('~/rvt-research/write-lab', '~/rvt-research/edit-lab', '~/rvt-research'): sys.path.insert(0, os.path.expanduser(p))
import wledit
T = os.path.join(R, 'tools', 'rvt_hide_link_in_view.py'); fails = 0
def rec(f, e):
    ed = wledit.Editor(f); pn, i, r, log, q = ed.trace(e); return bytes(ed.m.parts[pn]['joined'][i + 4:q])      # bytes 0-3: chain link
with tempfile.TemporaryDirectory() as td:
    out = os.path.join(td, 'o.rvt')
    r = subprocess.run([sys.executable, T, SRC, out, '196649', '1250030'], capture_output=True, text=True)
    ok = r.returncode == 0 and rec(out, 196649) == rec(TW, 196649); print('PASS' if ok else 'FAIL', 'view record equals the Revit twin', r.stdout.strip()[-80:], r.stderr.strip()[-200:]); fails += not ok
    out2 = os.path.join(td, 'o2.rvt'); r = subprocess.run([sys.executable, T, out, out2, '196649', '1250030'], capture_output=True, text=True)
    ok = r.returncode != 0 and 'already hidden' in (r.stdout + r.stderr) and not os.path.exists(out2); print('PASS' if ok else 'FAIL', 'second hide refused'); fails += not ok
    out3 = os.path.join(td, 'o3.rvt'); r = subprocess.run([sys.executable, T, SRC, out3, '1250030', '1250030'], capture_output=True, text=True)
    ok = r.returncode != 0 and 'REFUSED' in (r.stdout + r.stderr) and not os.path.exists(out3); print('PASS' if ok else 'FAIL', 'non-view element refused'); fails += not ok
    r = subprocess.run([sys.executable, T, SRC, SRC, '196649', '1250030'], capture_output=True, text=True)
    ok = r.returncode != 0 and 'REFUSED' in (r.stdout + r.stderr); print('PASS' if ok else 'FAIL', 'out == in refused'); fails += not ok
print('FAILS', fails); sys.exit(1 if fails else 0)
