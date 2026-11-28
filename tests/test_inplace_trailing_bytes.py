"""c1x-rvtmatrix 143c: in-place edit of a source with 81 trailing non-container bytes: save must succeed (or refuse cleanly) with original intact; the backup must equal the ORIGINAL bytes INCLUDING the tail; restore must bring them back. Prints mtimes before/after. Env SK_SRC/SK_YEAR/SK_ID."""
import os, sys, shutil, hashlib, subprocess, tempfile, time
S = os.path.expanduser(os.environ.get("SK_SRC") or "~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte"); YEAR = os.environ.get("SK_YEAR", "2024"); EID = os.environ.get("SK_ID", "24")
if not os.path.exists(S): print("skipped"); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sys.path.insert(0, os.path.expanduser("~/src/savegate")); from savegate import backup as B
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp(); fails = []
try:
    for name, mt in (("tail", 0),):
        D = "%s/%s" % (T, name); os.makedirs(D); P = D + "/ip.rvt"; shutil.copy(S, P); open(P, "ab").write(b"TRAILING-GARBAGE-0123456789" * 3); before = sha(P)
        open(D + "/gate.json", "w").write('{"rvt": {"%s": "open"}}' % YEAR)
        env = dict(os.environ, SAVEGATE_JOURNAL=D + "/j", SAVEGATE_CACHE=D + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=D + "/gate.json", RVTPLAT_MEM_GB=os.environ.get("RVTPLAT_MEM_GB", "3"))
        r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", EID, os.environ.get("SK_PARAM", "Comments"), "mt"], capture_output=True, text=True, env=env, timeout=1500)
        m1 = os.stat(P).st_mtime
        print(name, "rc", r.returncode, (r.stdout + r.stderr)[-160:].replace("\n", " "), "mtime before", int(mt), "after", int(m1), flush=True)
        ok = True
        if r.returncode == 0:
            ok &= sha(P) != before and subprocess.run([BIN, "check", P], capture_output=True).returncode == 0
            lb = B.list_backups(P); ok &= bool(lb) and sha(lb[0][1]) == before
            B.restore(P, 0); ok &= sha(P) == before
            print(name, "restore ok", sha(P) == before, "mtime after restore", int(os.stat(P).st_mtime), flush=True)
        else: ok &= sha(P) == before
        print(name, "OK" if ok else "FAIL"); 
        if not ok: fails.append(name)
finally: shutil.rmtree(T, ignore_errors=True)
assert not fails, fails
print("odd mtime ok")
