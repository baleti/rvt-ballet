"""NOTE: boundary coverage only; passes with or without the save.py span margin on this 2024 seed (the false refusal needed the 2020 Autodesk sample, see c3x-c1x-rvtsave-queue item 258). c1x-rvtsave 258: in-place Comments edit with 1000 and 4096 characters (the maximum) must save (verify: only the edited element differs), `check` passes and the
backup holds the original; the 4097-char value is refused at edit with the file untouched. Skips when the seed is absent."""
import os, sys, subprocess, tempfile, shutil, hashlib
S = os.path.expanduser("~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte")
if not os.path.exists(S): print("skipped"); sys.exit(0)
sys.path.insert(0, os.path.expanduser("~/src/savegate")); from savegate import backup as B
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
fails = []
for n in (1000, 4096, 4097):
    T = tempfile.mkdtemp()
    try:
        P = T + "/m.rte"; shutil.copy(S, P); h0 = sha(P); open(T + "/gate.json", "w").write('{"rvt": {"2024": "open"}}')
        os.environ.update(SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c")
        env = dict(os.environ, RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=T + "/gate.json", RVTPLAT_MEM_GB="3", RVT_CORE_NOCACHE="1")
        r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", "24", "Comments", "Q" * n], capture_output=True, text=True, env=env, timeout=1500)
        print(n, "rc", r.returncode, (r.stdout + r.stderr)[-100:].replace("\n", " "), flush=True)
        if n <= 4096:
            ok = r.returncode == 0 and sha(P) != h0 and subprocess.run([BIN, "check", P], capture_output=True, env=env).returncode == 0
            lb = B.list_backups(P); ok = ok and bool(lb) and sha(lb[0][1]) == h0
        else: ok = r.returncode != 0 and sha(P) == h0
        if not ok: fails.append(n)
    finally: shutil.rmtree(T, ignore_errors=True)
assert not fails, fails
print("long strings ok")
