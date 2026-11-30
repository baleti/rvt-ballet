"""c1x-rvtmatrix 176c: in-place set_string with SAVEGATE_CACHE pointing at an unwritable path (parent is a regular file). The save must either succeed verified
(check clean, edited) or refuse with the original byte-identical; never a damaged file, no tmp debris. Synthetic 2024 scene, offline."""
import os, sys, subprocess, tempfile, shutil, hashlib
S = os.path.expanduser("~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte")
if not os.path.exists(S): print("skipped"); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp()
try:
    P = T + "/m.rte"; shutil.copy(S, P); open(T + "/gate.json", "w").write('{"rvt": {"2024": "open"}}'); open(T + "/blocker", "w").write("x")
    env = dict(os.environ, RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=T + "/gate.json", RVTPLAT_MEM_GB="3", RVT_CORE_NOCACHE="1", SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/blocker/c")
    h0 = sha(P)
    r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", "24", "Comments", "uc"], capture_output=True, text=True, env=env, timeout=1500, cwd=T)
    print("rc", r.returncode, (r.stdout + r.stderr)[-200:].replace("\n", " "))
    assert "Traceback" not in r.stderr, r.stderr[-400:]
    if r.returncode == 0:
        assert sha(P) != h0, "rc 0 but unchanged"
        assert subprocess.run([BIN, "check", P], capture_output=True, env=env).returncode == 0, "check failed"
    else: assert sha(P) == h0, "refused but file changed"
    left = [x for x in os.listdir(T) if x.startswith(".m.rte") and "lock" not in x]; assert not left, left
    print("unwritable cache ok")
finally: shutil.rmtree(T, ignore_errors=True)
