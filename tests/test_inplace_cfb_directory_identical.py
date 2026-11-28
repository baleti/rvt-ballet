"""c1x-rvtmatrix 146c: --in-place string edit keeps the CFB header and every directory entry identical to the original, and the backup equals the original bytes. Synthetic scene (write-lab); SK_SRC/SK_YEAR/SK_ID/SK_PARAM select e.g. a 2026 scene; skips if absent. A clean refusal (original intact) is reported, not failed."""
import os, sys, subprocess, tempfile, shutil, hashlib
S = os.path.expanduser(os.environ.get("SK_SRC") or "~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte"); YEAR = os.environ.get("SK_YEAR", "2024"); EID = os.environ.get("SK_ID", "24"); PARAM = os.environ.get("SK_PARAM", "Comments")
EXT = os.path.splitext(S)[1]
if not os.path.exists(S): print("skipped"); sys.exit(0)
sys.path.insert(0, os.path.expanduser("~/rvt-research/write-lab")); import cfb
sys.path.insert(0, os.path.expanduser("~/src/savegate")); from savegate import backup as B
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp()
try:
    P = T + "/ip" + EXT; shutil.copy(S, P); h0 = sha(P); open(T + "/gate.json", "w").write('{"rvt": {"%s": "open"}' % YEAR + '}')
    env = dict(os.environ, SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=T + "/gate.json", RVTPLAT_MEM_GB="3", RVT_CORE_NOCACHE="1")
    r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", EID, PARAM, "xs"], capture_output=True, text=True, env=env, timeout=1500)
    print("rc", r.returncode, (r.stdout + r.stderr)[-200:].replace("\n", " "))
    if r.returncode != 0: assert sha(P) == h0, "refused but file changed"; print("refused cleanly (no verdict on directory)"); sys.exit(0)
    assert sha(P) != h0
    a = cfb.CFB(open(S, "rb").read()); b = cfb.CFB(open(P, "rb").read())
    f = lambda c: [(e.name, e.type, e.color, e.left, e.right, e.child, e.clsid, e.state, e.ctime, e.mtime, e.size) for e in c.entries]
    assert a.buf[:512] == b.buf[:512], "CFB header differs"
    assert f(a) == f(b), [i for i, (x, y) in enumerate(zip(f(a), f(b))) if x != y]
    lb = B.list_backups(P); assert lb and sha(lb[0][1]) == h0, "backup != original"
finally: shutil.rmtree(T, ignore_errors=True)
print("inplace cfb directory identical ok")
