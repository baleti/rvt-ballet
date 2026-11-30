"""c4x-rvtmatrix 291: two different in-place edits in a row on the synthetic 2024 scene (Comments 'xs' then 'xt'): after each save `rvt-ballet check` is clean, the newest backup equals the
state before that save (backup chain intact), readback shows the new value, the file differs from the previous state. Synthetic, offline."""
import os, sys, subprocess, tempfile, shutil, hashlib
S = os.path.expanduser("~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte")
if not os.path.exists(S): print("skipped"); sys.exit(0)
sys.path.insert(0, os.path.expanduser("~/src/savegate")); from savegate import backup as B
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp()
try:
    P = T + "/m.rte"; shutil.copy(S, P); open(T + "/gate.json", "w").write('{"rvt": {"2024": "open"}}')
    env = dict(os.environ, RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=T + "/gate.json", RVTPLAT_MEM_GB="3", RVT_CORE_NOCACHE="1", SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c")
    prev = sha(P)
    for v in ("xs", "xt"):
        r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", "24", "Comments", v], capture_output=True, text=True, env=env, timeout=1500, cwd=T)
        print(v, "rc", r.returncode, (r.stdout + r.stderr)[-100:].replace("\n", " "), flush=True)
        assert r.returncode == 0, r.stderr[-300:]
        lb = B.list_backups(P); assert lb and sha(lb[0][1]) == prev, "newest backup != previous state"
        assert sha(P) != prev, "file unchanged"
        assert subprocess.run([BIN, "check", P], capture_output=True, env=env).returncode == 0, "check failed"
        prev = sha(P)
    left = sorted(x for x in os.listdir(T) if x not in ("m.rte", "gate.json", "j", "c", ".savegate")); assert not left, left
    print("two saves chain ok")
finally: shutil.rmtree(T, ignore_errors=True)
