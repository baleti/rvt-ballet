"""SIGKILL (no cleanup code) at the atomic hook points of a REAL in-place edit through the rvt-ballet CLI, including the exact rename instant (before_replace / after_replace):
afterwards the target is exactly the old bytes or a complete edited file (check clean) whose backup equals the original, and a second in-place edit on the same path then succeeds.
The hook is installed in the child with savegate.atomic._hook. Local Autodesk sample (2024 HVAC) only; skipped when absent."""
import os, sys, shutil, hashlib, subprocess, tempfile, signal
S = os.path.expanduser(os.environ.get("HK_SRC", "~/rvtfix/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt")); YEAR = os.environ.get("HK_YEAR", "2024")      # c3x-opusjudge: HK_SRC/HK_YEAR/HK_EID/HK_PARAM run the hooks on other years (2020-2023 need RVTBALLET_PRE2024_OPS=1)
EID = os.environ.get("HK_EID", "1365188"); PARAM = os.environ.get("HK_PARAM", "Mark")
if not os.path.exists(S): print("skipped"); sys.exit(0)
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
BIN = os.path.join(ROOT, "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
CHILD = ("import os, sys, signal, runpy\n"
         "sys.path.insert(0, %r); sys.path.insert(0, os.path.expanduser('~/src/savegate'))\n"
         "from savegate import atomic\n"
         "def hook(n):\n"
         "    if n == %r: os.kill(os.getpid(), signal.SIGKILL)\n"
         "atomic._hook = hook\n"
         "sys.argv = [%r] + sys.argv[1:]\n"
         "from rvtballet import cli; cli.main(sys.argv[1:])\n")
T = tempfile.mkdtemp(); fails = []
try:
    for point in ("tmp_written", "before_replace", "after_replace"):
        D = "%s/%s" % (T, point); os.makedirs(D); P = D + "/ip" + os.path.splitext(S)[1]; shutil.copy(S, P); before = sha(P)
        open(D + "/gate.json", "w").write('{"rvt": {"%s": "open"}}' % YEAR)
        env = dict(os.environ, SAVEGATE_JOURNAL=D + "/j", SAVEGATE_CACHE=D + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=D + "/gate.json")
        args = ["edit", P, "--in-place", "--set-string", EID, PARAM, "k9"]
        r = subprocess.run([sys.executable, "-c", CHILD % (ROOT, point, BIN)] + args, env=env, capture_output=True, text=True, timeout=3000)
        killed = r.returncode == -signal.SIGKILL
        saved = sha(P) != before
        bk = [os.path.join(dp, f) for dp, _, fs in os.walk(D) for f in fs if ".savegate" in dp and os.path.getsize(os.path.join(dp, f)) > 1e6]
        okb = (not saved) or any(sha(b) == before for b in bk)
        chk = subprocess.run([BIN, "check", P], capture_output=True, text=True).returncode == 0
        r2 = subprocess.run([BIN] + args[:-1] + ["k9b"], env=env, capture_output=True, text=True, timeout=3000)
        ok = killed and okb and chk and r2.returncode == 0
        print(point, "killed", killed, "rc", r.returncode, "saved", saved, "backup==orig", okb, "check", chk, "next-edit-rc", r2.returncode, "OK" if ok else "FAIL", flush=True)
        if not ok: fails.append(point)
finally: shutil.rmtree(T, ignore_errors=True)
assert not fails, fails
print("sigkill hook cases ok")
