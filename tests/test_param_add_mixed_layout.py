"""c5x-rvttype 129: RVTGEN_MIXED=1 param add on a VENDOR-ORIGINAL Structural 2024 sample keeps the partition Revit-like: only 6 members differ from the source
(header region + one overflow member + the 2 boundary members), every other member byte-identical; selfcheck clean. (Revit 2024 verdict: opens clean, cmp 0/0.) Skips without the local corpus."""
import os, sys, glob, subprocess, tempfile
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research/edit-lab', '~/rvt-research/write-lab', '~/rvt-research')]
S = sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/*Structural.rvt')))
if not S: print('skip'); sys.exit(0)
import cfb, rvtw, selfcheck
def mem(f):
    c = cfb.CFB(open(f, 'rb').read()); s = [n for n in c.streams() if n.startswith('Partitions/')][0]
    P = rvtw.Stream(c.streams()[s].data).payload; return [selfcheck._inflate(P, a)[0] for a, b, _ in selfcheck._members(P)]
with tempfile.TemporaryDirectory() as d:
    o = os.path.join(d, 'o.rvt'); env = dict(os.environ, RVTGEN_MIXED='1')
    r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'rvt_param_add_gen.py'), S[0], o], env=env, capture_output=True, text=True)
    assert r.returncode == 0 and os.path.exists(o), r.stderr[-300:]
    A, B = mem(S[0]), mem(o); sa = set(A); diff = [k for k, x in enumerate(B) if x not in sa]
    assert len(B) == len(A) + 3 and len(diff) == 6, (len(A), len(B), diff)
    assert selfcheck.check(S[0], o, added=5) == []
print('OK mixed layout, differing members', diff)
