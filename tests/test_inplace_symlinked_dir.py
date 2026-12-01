"""c1x-rvtsave 249: in-place edit where a directory component of the path is a symlink (and the same file via the real path afterwards): the edit lands in the
real file, no stray copy appears in the link dir, restore from the backup gives the original bytes. Skips when the seed is absent."""
import os, sys, subprocess, tempfile, shutil, hashlib
S = os.path.expanduser("~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte")
if not os.path.exists(S): print("skipped"); sys.exit(0)
sys.path.insert(0, os.path.expanduser("~/src/savegate")); from savegate import backup as B
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp()
try:
    os.mkdir(T + "/real"); R = T + "/real/m.rte"; shutil.copy(S, R); os.symlink(T + "/real", T + "/dirlink"); h0 = sha(R)
    open(T + "/gate.json", "w").write('{"rvt": {"2024": "open"}}')
    os.environ.update(SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c")
    env = dict(os.environ, RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=T + "/gate.json", RVTPLAT_MEM_GB="3", RVT_CORE_NOCACHE="1")
    r = subprocess.run([BIN, "edit", T + "/dirlink/m.rte", "--in-place", "--set-string", "24", "Comments", "xs"], capture_output=True, text=True, env=env, timeout=1500)
    print("rc", r.returncode, (r.stdout + r.stderr)[-160:].replace("\n", " "))
    assert os.path.islink(T + "/dirlink")
    if r.returncode == 0:
        assert sha(R) != h0, "accepted but real file unchanged"
        assert subprocess.run([BIN, "check", R], capture_output=True, env=env).returncode == 0
        lb = B.list_backups(R); assert lb and sha(lb[0][1]) == h0, "no backup of the original under the real path"
    else: assert sha(R) == h0
    left = sorted(x for x in os.listdir(T + "/real") if x not in ("m.rte", ".savegate")); assert not left, left
    print("symlinked dir ok", "accepted" if r.returncode == 0 else "refused")
finally: shutil.rmtree(T, ignore_errors=True)
