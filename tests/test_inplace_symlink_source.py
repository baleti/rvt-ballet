"""c1x-rvtsave 247: in-place edit through a symlink path. Outcome must be either refusal with the target untouched, or the edit lands in the
TARGET file and the symlink survives (never a symlink silently replaced by a regular file while the target stays stale). Skips when the seed is absent."""
import os, sys, subprocess, tempfile, shutil, hashlib
S = os.path.expanduser("~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte")
if not os.path.exists(S): print("skipped"); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp()
try:
    os.mkdir(T + "/real"); os.mkdir(T + "/link")
    R = T + "/real/m.rte"; L = T + "/link/m.rte"; shutil.copy(S, R); os.symlink(R, L); h0 = sha(R)
    open(T + "/gate.json", "w").write('{"rvt": {"2024": "open"}}')
    env = dict(os.environ, RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=T + "/gate.json", SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c", RVTPLAT_MEM_GB="3", RVT_CORE_NOCACHE="1")
    r = subprocess.run([BIN, "edit", L, "--in-place", "--set-string", "24", "Comments", "xs"], capture_output=True, text=True, env=env, timeout=1500)
    print("rc", r.returncode, (r.stdout + r.stderr)[-200:].replace("\n", " "))
    link_kept = os.path.islink(L)
    if r.returncode == 0:
        assert link_kept and os.path.realpath(L) == os.path.realpath(R), "symlink replaced by a regular file"
        assert sha(R) != h0, "accepted but target unchanged"
        assert subprocess.run([BIN, "check", R], capture_output=True, env=env).returncode == 0
    else:
        assert sha(R) == h0, "refused but target changed"
        assert link_kept, "refused but symlink gone"
    print("symlink source ok", "accepted" if r.returncode == 0 else "refused")
finally: shutil.rmtree(T, ignore_errors=True)
