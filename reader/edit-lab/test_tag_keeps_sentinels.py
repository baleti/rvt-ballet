"""c2x-opusadds q91: add_tag on a 4-byte-id year took the invalid-id sentinel (-1 = 4294967295, < 2**40) as the template's old target and rewrote
EVERY -1 id of the new tag to the new target (rst_basic 2023: 14 of 14; Revit 2023 silently dropped the tag, VM q90j/q90k). Revit's own new tag keeps
all 14 (witness). The new tag must keep the template's -1 count and name the new target once. Autodesk 2023 sample; skips when absent."""
import os, sys, subprocess, tempfile
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(H)
sys.path[:0] = [R, os.path.join(R, 'write-lab'), os.path.expanduser('~/src/rvt-ballet')]
SRC = os.path.expanduser('~/rvt-research/corpus/2023/36_rst_basic_sample_project.rvt')
if not os.path.exists(SRC): print('skip'); sys.exit(0)
os.environ['RVT_CORE_NOCACHE'] = '1'
import rvt_xcache
def tagfields(f, eid):
    return next(str(r.get('fields')) for (e, c), r in rvt_xcache.get_x_ro(f)['recs'].items() if int(e) == eid and c == 'IndependentTag')
with tempfile.TemporaryDirectory() as td:
    out = os.path.join(td, 't.rvt')
    r = subprocess.run([sys.executable, os.path.join(H, 'rvtedit.py'), SRC, out, 'at:1252002:1046268:1:1'], capture_output=True, text=True, timeout=3000)
    nid = int(next(l.split()[-1] for l in r.stdout.splitlines() if l.startswith('new tag')))
    new, tpl = tagfields(out, nid), tagfields(SRC, 1252002)
c_new, c_tpl = new.count('EID(4294967295)'), tpl.count('EID(4294967295)')
print('new tag', nid, '-1 ids', c_new, 'template', c_tpl, 'target refs', new.count('EID(1046268)'))
if c_new != c_tpl or new.count('EID(1046268)') < 1: print('FAIL: the new tag lost -1 ids (rewritten to the target)'); sys.exit(1)
print('PASS')
