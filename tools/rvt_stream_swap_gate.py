"""Cross-year stream swap check of the save gate: for every stream name present in both A and B, rebuild A as a valid CFB with that one stream taken from B
(a different Revit year/file) and hand it to the gate. Expected: refused. Accepted = ESCAPE (sev 1). Control: A rebuilt with its own data (identity) is reported.
Usage: rvt_stream_swap_gate.py A.rte B.rte"""
import os, sys, tempfile, shutil
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = _T + '/snap'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
from rvtballet import save
import cfb
src = os.path.join(_T, 'src.rvt'); shutil.copy(sys.argv[1], src); ba = open(src, 'rb').read(); bb = open(sys.argv[2], 'rb').read()
def streams(b):
    c = cfb.CFB(b); return c, {c.path(e): e for e in c.entries if e.type == 2}
ca, sa = streams(ba); cb_, sb = streams(bb); data_b = {k: cb_._read(e) for k, e in sb.items()}; ss = save.SaveSessions(); bad = 0
def rebuild(name, data):
    c, s = streams(ba)
    for k, e in s.items(): e.data = data if k == name else c._read(e)
    o = os.path.join(_T, 'r.rvt'); cfb.write(c, o); return open(o, 'rb').read()
def judge(label, y):
    global bad
    dest = os.path.join(_T, 'o.rvt')
    try: save.save_as(ss, 'm', src, dest, new_bytes=y, manifest={'modified': []}); print('ACCEPTED', label); os.remove(dest); return True
    except Exception as e: print('refused', label, type(e).__name__, str(e)[:160].replace(chr(10), ' '), flush=True); return False
print('control identity rebuild:'); judge('identity', rebuild(None, None) if False else rebuild('\0none', b''))
if sys.argv[2] == sys.argv[1] or os.environ.get('SELF'):      # same-file mode: replace /Partitions/N with /Partitions/M (N != M), same year
    parts = sorted(k for k in sa if k.startswith('/Partitions/')); print('partitions', len(parts))
    for a, m in zip(parts, parts[1:] + parts[:1]):
        if a != m and data_b.get(m) != ca._read(sa[a]) and judge('%s <- %s' % (a, m), rebuild(a, data_b[m])): bad += 1; print('ESCAPE', a)
    sa = {}
for name in sa:
    if name in data_b and data_b[name] != ca._read(sa[name]):
        if judge(name, rebuild(name, data_b[name])): bad += 1; print('ESCAPE', name)
print('ESCAPES', bad); shutil.rmtree(_T, ignore_errors=True); sys.exit(1 if bad else 0)
