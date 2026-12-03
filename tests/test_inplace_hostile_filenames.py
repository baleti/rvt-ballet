"""c1x-rvtmatrix 156c: in-place edit of files named '-x.rte' (looks like an option), 'a\\nb.rte' (newline), 'semi;colon $(x).rte' and a 200-char name: each must save with backup == original and a passing check, or refuse cleanly with the file untouched; relative path with the dash name too. Synthetic 2024 scene (write-lab); skips if absent."""
import os, sys, subprocess, tempfile, shutil, hashlib
S = os.path.expanduser("~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte")
if not os.path.exists(S): print("skipped"); sys.exit(0)
sys.path.insert(0, os.path.expanduser("~/src/savegate")); from savegate import backup as B
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
NAMES = ["-x.rte", "a\nb.rte", "semi;colon $(touch pwned) `id`.rte", "n" * 196 + ".rte"]
fails = []
for nm in NAMES:
    T = tempfile.mkdtemp()
    try:
        P = os.path.join(T, nm); shutil.copy(S, P); h0 = sha(P); open(T + "/gate.json", "w").write('{"rvt": {"2024": "open"}}')
        os.environ.update(SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c")
        env = dict(os.environ, RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=T + "/gate.json", RVTPLAT_MEM_GB="3", RVT_CORE_NOCACHE="1")
        arg = ("./" + nm) if nm.startswith("-") else P
        r = subprocess.run([BIN, "edit", arg, "--in-place", "--set-string", "24", "Comments", "xs"], capture_output=True, text=True, env=env, timeout=1500, cwd=T)
        print(repr(nm[:30]), "rc", r.returncode, (r.stdout + r.stderr)[-110:].replace("\n", " "), flush=True)
        ok = not os.path.exists(os.path.join(T, "pwned")) and not os.path.exists("pwned")
        if r.returncode == 0:
            lb = B.list_backups(P); ok &= bool(lb) and sha(lb[0][1]) == h0 and sha(P) != h0
            ok &= subprocess.run([BIN, "check", P], capture_output=True, env=env).returncode == 0
        else: ok &= sha(P) == h0
        left = sorted(x for x in os.listdir(T) if x not in ("gate.json", "j", "c", ".savegate", nm)); ok &= not left
        if left: print("  debris:", left)
        if not ok: fails.append(nm)
    finally: shutil.rmtree(T, ignore_errors=True)
assert not fails, fails
print("hostile filenames ok")
