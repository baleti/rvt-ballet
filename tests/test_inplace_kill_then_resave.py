"""c2x-rvtquery 29: SIGKILL an in-place edit once the gate temp copy exists (verify phase), then run a NORMAL in-place edit of the same file with the same journal/cache: it must succeed (no stale lock/.sgtmp blocks it), the original must have been intact after the kill, and after the second save no stale hidden temp of the first run remains older than the save. Env: SK_SRC / SK_YEAR (default 2026 HVAC sample), RVTPLAT_MEM_GB, SK_ID (element id for Mark)."""
import os, sys, shutil, hashlib, subprocess, tempfile, time, signal
S = os.path.expanduser(os.environ.get("SK_SRC") or "~/rvtfix/corpus/2026/54_Snowdon_Towers_Sample_HVAC.rvt"); YEAR = os.environ.get("SK_YEAR", "2026"); EID = os.environ.get("SK_ID", "1365188")
if not os.path.exists(S): print("skipped"); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp()
try:
    D = T + "/d"; os.makedirs(D); P = D + "/ip.rvt"; shutil.copy(S, P); before = sha(P); size0 = os.path.getsize(S)
    open(D + "/gate.json", "w").write('{"rvt": {"%s": "open"}}' % YEAR)
    env = dict(os.environ, SAVEGATE_JOURNAL=D + "/j", SAVEGATE_CACHE=D + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=D + "/gate.json")
    cmd = lambda v: [BIN, "edit", P, "--in-place", "--set-string", EID, "Mark", v]
    p = subprocess.Popen(cmd("k1"), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, start_new_session=True)
    def grown():
        for dp, _, fs in os.walk(D):
            for f in fs:
                q = os.path.join(dp, f)
                if q != P and not f.startswith("gate") and "/j" not in q and "/c" not in q and ".savegate" not in dp:
                    try:
                        if os.path.getsize(q) >= size0: return True
                    except OSError: pass
        return False
    t0 = time.time()
    while p.poll() is None and time.time() - t0 < 3000 and not grown(): time.sleep(0.05)
    done = p.poll() is not None
    if not done:
        try: os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError: pass
    p.wait(); time.sleep(1)
    print("first run", "finished-before-kill" if done else "SIGKILLed", "rc", p.returncode, flush=True)
    assert done or sha(P) == before, "original changed by killed save"
    hid1 = sorted(f for f in os.listdir(D) if f.startswith(".") and f != ".ip.rvt.savegate")
    print("hidden after kill", hid1, flush=True)
    # second, normal save
    r = subprocess.run(cmd("k2"), capture_output=True, text=True, env=env, timeout=3000)
    print("second run rc", r.returncode, (r.stdout + r.stderr)[-300:].replace("\n", " "), flush=True)
    assert r.returncode == 0, "next in-place save after a killed one failed"
    assert sha(P) != before, "second save did not change the file"
    chk = subprocess.run([BIN, "check", P], capture_output=True, text=True).returncode == 0
    assert chk, "check failed after second save"
    hid2 = sorted(f for f in os.listdir(D) if f.startswith(".") and f != ".ip.rvt.savegate")
    print("hidden after second save", hid2, flush=True)
    stale = [f for f in hid1 if f in hid2 and f.endswith(".sgtmp")]
    assert not stale, "stale temp of killed save survived next save: %s" % stale
    print("OK kill then resave")
finally: shutil.rmtree(T, ignore_errors=True)
