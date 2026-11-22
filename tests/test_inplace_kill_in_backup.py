"""c2x-rvtquery 30/31: SIGKILL while the backup copy under .savegate is partly written. Afterwards the original must be byte-identical, any backup file present must be either complete (== original) or not offered as valid by 'restore'; the next in-place edit must succeed. Env SK_SRC/SK_YEAR/SK_ID."""
import os, sys, shutil, hashlib, subprocess, tempfile, time, signal
S = os.path.expanduser(os.environ.get("SK_SRC") or "~/rvtfix/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt"); YEAR = os.environ.get("SK_YEAR", "2024"); EID = os.environ.get("SK_ID", "1365188")
if not os.path.exists(S): print("skipped"); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp()
try:
    D = T + "/d"; os.makedirs(D); P = D + "/ip.rvt"; shutil.copy(S, P); before = sha(P); size0 = os.path.getsize(S)
    open(D + "/gate.json", "w").write('{"rvt": {"%s": "open"}}' % YEAR)
    env = dict(os.environ, SAVEGATE_JOURNAL=D + "/j", SAVEGATE_CACHE=D + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=D + "/gate.json")
    cmd = lambda v: [BIN, "edit", P, "--in-place", "--set-string", EID, "Mark", v]
    p = subprocess.Popen(cmd("b1"), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, start_new_session=True)
    def bk():
        r = []
        for dp, _, fs in os.walk(D + "/.savegate"):
            for f in fs:
                try: r.append((os.path.join(dp, f), os.path.getsize(os.path.join(dp, f))))
                except OSError: pass
        return r
    t0 = time.time(); hit = None
    while p.poll() is None and time.time() - t0 < 1500 and hit is None:
        for q, s in bk():
            if q.endswith(".part") and 0.3 * size0 <= s < size0: hit = s
        time.sleep(0.005)
    done = p.poll() is not None
    if not done:
        try: os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError: pass
    p.wait(); time.sleep(1)
    print("first run", "finished" if done else "SIGKILLed", "partial-backup-size-seen", hit, "size0", size0, flush=True)
    files = bk(); print("backup files after kill", [(os.path.basename(q), s) for q, s in files], flush=True)
    assert done or sha(P) == before, "original changed"
    partial = [q for q, s in files if 0 < s < size0 and s > 1e6]
    sys.path.insert(0, os.path.expanduser("~/src/savegate")); from savegate import backup as B
    lb = B.list_backups(P); print("listed backups", [(os.path.basename(x[1]), x[2]) for x in lb], flush=True)
    for x in lb: assert x[2] == size0 and B.verify_backup(x[1]), "a partial/damaged backup is listed as valid"
    if lb:
        try: B.restore(P, 0)
        except Exception as e: print("restore raised", e)
        assert sha(P) == before, "restore from the listed backup changed the file contents"
    r = subprocess.run(cmd("b2"), capture_output=True, text=True, env=env, timeout=1500)
    print("second run rc", r.returncode, (r.stdout + r.stderr)[-200:].replace("\n", " "), flush=True)
    assert r.returncode == 0, "next save failed"
    assert subprocess.run([BIN, "check", P], capture_output=True).returncode == 0
    print("OK kill in backup (partial seen: %s)" % bool(hit))
finally: shutil.rmtree(T, ignore_errors=True)
