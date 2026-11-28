"""c1x-rvtmatrix 145c: SAVE AS of a string edit keeps the CFB header and every directory entry (name, type, colour, tree links, clsid, state bits, times, size) identical to the source. Synthetic 2024 scene (write-lab); skips if absent."""
import os, sys, subprocess, tempfile, shutil
S = os.path.expanduser("~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte")
if not os.path.exists(S): print("skipped"); sys.exit(0)
sys.path.insert(0, os.path.expanduser("~/rvt-research/write-lab")); import cfb
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
T = tempfile.mkdtemp()
try:
    O = T + "/o.rte"; env = dict(os.environ, RVTPLAT_MEM_GB="3", RVT_CORE_NOCACHE="1", SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c")
    r = subprocess.run([BIN, "edit", S, "-o", O, "--set-string", "24", "Comments", "xs"], capture_output=True, text=True, env=env, timeout=1500)
    assert r.returncode == 0 and os.path.exists(O), (r.stdout + r.stderr)[-300:]
    a = cfb.CFB(open(S, "rb").read()); b = cfb.CFB(open(O, "rb").read())
    f = lambda c: [(e.name, e.type, e.color, e.left, e.right, e.child, e.clsid, e.state, e.ctime, e.mtime, e.size) for e in c.entries]
    assert a.buf[:512] == b.buf[:512], "CFB header differs"
    assert f(a) == f(b), [i for i, (x, y) in enumerate(zip(f(a), f(b))) if x != y]
finally: shutil.rmtree(T, ignore_errors=True)
print("cfb directory identical ok")
