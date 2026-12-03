"""c2x-opusadds q86: a new TextNote must not be listed in its owner view's ElementParents.m_deletion. Revit does not list text notes there
(Autodesk rst_basic 2023: 229 of 229 vendor TextNotes occur only in their own records, 5 raw occurrences); the old add_text did, and a later
delete of that note left the id dangling in the view header (q82). Builds tn on the Autodesk 2023 sample; skips when absent."""
import os, sys, struct, subprocess, tempfile
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(H), 'write-lab'))
SRC = os.path.expanduser('~/rvt-research/corpus/2023/36_rst_basic_sample_project.rvt')
if not os.path.exists(SRC): print('skip'); sys.exit(0)
import cfb, rvtw, wlpart
def count(f, i):
    J = b''.join(b''.join(bytes(m['raw']) for m in wlpart.Partition(rvtw.Stream(e.data), hs=16).mem) for n, e in cfb.CFB(open(f, 'rb').read()).streams().items() if n.startswith('Partitions/'))
    return J.count(struct.pack('<I', i))
with tempfile.TemporaryDirectory() as td:
    out = os.path.join(td, 't.rvt'); env = {k: v for k, v in os.environ.items() if k != 'RVTEDIT_TN_VIEW_DELETION'}
    r = subprocess.run([sys.executable, os.path.join(H, 'rvtedit.py'), SRC, out, 'tn:1386126:1:1:q86 test'], capture_output=True, text=True, env=env, timeout=3000)
    nid = int(next(l.split()[-1] for l in r.stdout.splitlines() if l.startswith('new text')))
    c_new, c_tpl = count(out, nid), count(SRC, 1386126)
print('new text', nid, 'occurrences', c_new, 'vendor template', c_tpl)
if c_new != c_tpl: print('FAIL: the new TextNote id occurs %d times, a vendor TextNote %d (extra = owner view m_deletion entry)' % (c_new, c_tpl)); sys.exit(1)
print('PASS')
