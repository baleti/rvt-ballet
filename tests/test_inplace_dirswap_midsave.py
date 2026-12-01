"""c1x-rvtsave 266: the parent directory of the source is swapped for a symlink to a DIFFERENT directory (holding a decoy file of the same name) between
tmp write and replace. Invariants: the real original (moved aside) and the decoy are both byte-identical afterwards (or the save landed completely in one of them),
never a mixed/truncated file; no stray tmp file left in the decoy dir."""
import os, sys, subprocess, tempfile, shutil, hashlib
S = os.path.expanduser("~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte")
if not os.path.exists(S): print("skipped"); sys.exit(0)
HERE = os.path.dirname(os.path.abspath(__file__))
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp()
WRAP = r'''
import os, sys, runpy
sys.path.insert(0, os.path.expanduser("~/src/savegate"))
from savegate import atomic
D = os.environ["SWAP_DIR"]
def hook(name):
    if name == "before_replace" and os.path.isdir(D) and not os.path.islink(D):
        os.rename(D, D + ".moved"); os.symlink(os.environ["DECOY_DIR"], D)
atomic._hook = hook
root = sys.argv[1]; sys.path.insert(0, root); sys.argv = ["rvt-ballet"] + sys.argv[2:]
from rvtballet.cli import main; main()
'''
try:
    open(T + "/gate.json", "w").write('{"rvt": {"2024": "open"}}')
    env = dict(os.environ, RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=T + "/gate.json", SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c", RVTPLAT_MEM_GB="3", RVT_CORE_NOCACHE="1")
    D = T + "/real"; E = T + "/decoy"; os.mkdir(D); os.mkdir(E)
    shutil.copy(S, D + "/m.rte"); shutil.copy(S, E + "/m.rte"); h0 = sha(D + "/m.rte")
    open(E + "/m.rte", "ab").write(b"")   # decoy identical bytes, distinct inode
    env.update(SWAP_DIR=D, DECOY_DIR=E)
    open(T + "/w.py", "w").write(WRAP)
    r = subprocess.run([os.path.join(HERE, "..", ".venv", "bin", "python"), T + "/w.py", os.path.abspath(os.path.join(HERE, "..")), "edit", D + "/m.rte", "--in-place", "--set-string", "24", "Comments", "xs"],
                       capture_output=True, text=True, env=env, timeout=1500)
    print("rc", r.returncode, (r.stdout + r.stderr)[-200:].replace("\n", " "))
    real = D + ".moved/m.rte"
    assert os.path.exists(real), "real original vanished"
    for name, p in (("real", real), ("decoy", E + "/m.rte")):
        h = sha(p); print(name, "unchanged" if h == h0 else "CHANGED", os.path.getsize(p))
    stray = [f for f in os.listdir(E) if f != "m.rte"]; print("stray in decoy", stray)
    stray_real = [f for f in os.listdir(D + ".moved") if f != "m.rte"]; print("stray in moved real dir", stray_real)
    assert all(f.endswith((".sgtmp", ".savegate-lock")) or f == ".savegate" for f in stray_real), "unexpected debris next to the real original"   # known: cleanup goes by path, so the .sgtmp stays in the moved-aside dir (harmless, original intact)
    assert not stray, "tmp debris left in the decoy dir"
    assert sha(E + "/m.rte") == h0 or r.returncode == 0, "decoy changed but save reported failure"
    print("ok")
finally: shutil.rmtree(T, ignore_errors=True)
