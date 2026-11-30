"""c4x-rvtmatrix 292: in-place edit when the source file is read-only (chmod 444) and when its directory is read-only (chmod 555):
each must either save with a byte-identical backup or refuse, but never leave the original changed without a backup, and never leave debris. Synthetic scene only."""
import os, sys, subprocess, tempfile, shutil, hashlib, stat
S = os.path.expanduser("~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte")
if not os.path.exists(S): print("skipped"); sys.exit(0)
sys.path.insert(0, os.path.expanduser("~/src/savegate")); from savegate import backup as B
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
fails = []
for mode in ("file444", "dir555"):
    T = tempfile.mkdtemp(); D = os.path.join(T, "d"); os.mkdir(D)
    try:
        P = os.path.join(D, "m.rte"); shutil.copy(S, P); h0 = sha(P)
        open(T + "/gate.json", "w").write('{"rvt": {"2024": "open"}}')
        if mode == "file444": os.chmod(P, 0o444)
        else: os.chmod(D, 0o555)
        env = dict(os.environ, RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=T + "/gate.json", RVTPLAT_MEM_GB="3", RVT_CORE_NOCACHE="1", SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c")
        r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", "24", "Comments", "xs"], capture_output=True, text=True, env=env, timeout=1500, cwd=T)
        os.chmod(D, 0o755)
        print(mode, "rc", r.returncode, (r.stdout + r.stderr)[-130:].replace("\n", " "), flush=True)
        ok = True
        if r.returncode == 0:
            lb = B.list_backups(P); ok &= bool(lb) and sha(lb[0][1]) == h0
            ok &= subprocess.run([BIN, "check", P], capture_output=True, env=env).returncode == 0
        else: ok &= sha(P) == h0
        left = sorted(x for x in os.listdir(D) if x not in ("m.rte", ".savegate"))
        if left: print("  debris:", left); ok = False
        print("  original changed:", sha(P) != h0, "ok" if ok else "BAD")
        if not ok: fails.append(mode)
    finally:
        os.chmod(D, 0o755); shutil.rmtree(T, ignore_errors=True)
assert not fails, fails
print("readonly source ok")
