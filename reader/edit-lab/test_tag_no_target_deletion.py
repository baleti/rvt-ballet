"""c2x-opusadds q90: a new IndependentTag must not be listed in its target's ElementParents.m_deletion. Revit does not (Autodesk rst_basic 2023:
30 of 30 vendor tags and Revit's own new tag in a witness occur 5 times, own records only); the old add_tag wrote a 6th occurrence (the target
header entry), the same shape that left a dangling id after deleting our text ADD (q82). Builds a tag on the Autodesk 2023 sample; skips when absent."""
import os, sys, struct, subprocess, tempfile
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(H), 'write-lab'))
SRC = os.path.expanduser('~/rvt-research/corpus/2023/36_rst_basic_sample_project.rvt')
if not os.path.exists(SRC): print('skip'); sys.exit(0)
import cfb, rvtw, wlpart
def count(f, i):
    J = b''.join(b''.join(bytes(m['raw']) for m in wlpart.Partition(rvtw.Stream(e.data), hs=16).mem) for n, e in cfb.CFB(open(f, 'rb').read()).streams().items() if n.startswith('Partitions/'))
    return J.count(struct.pack('<I', i))
with tempfile.TemporaryDirectory() as td:
    out = os.path.join(td, 't.rvt'); env = {k: v for k, v in os.environ.items() if k != 'RVTEDIT_TAG_TARGET_DELETION'}
    r = subprocess.run([sys.executable, os.path.join(H, 'rvtedit.py'), SRC, out, 'at:1252002:983011:1:1'], capture_output=True, text=True, env=env, timeout=3000)
    nid = int(next(l.split()[-1] for l in r.stdout.splitlines() if l.startswith('new tag')))
    c_new, c_tpl = count(out, nid), count(SRC, 1252002)
print('new tag', nid, 'occurrences', c_new, 'vendor template', c_tpl)
if c_new != c_tpl: print('FAIL: the new tag id occurs %d times, a vendor tag %d (extra = target m_deletion entry)' % (c_new, c_tpl)); sys.exit(1)
print('PASS')
