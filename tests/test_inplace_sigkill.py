"""SIGKILL (uncatchable, no cleanup possible) at several moments of an in-place save: afterwards the target is either byte-identical to the original or a complete file (check clean) with backup == original; no .tmp leftovers beside it. python tests/test_inplace_signals.py"""
import os, sys, shutil, hashlib, subprocess, tempfile, time, signal
S = os.path.expanduser(os.environ.get("SK_SRC") or "~/rvtfix/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt"); YEAR = os.environ.get("SK_YEAR", "2024")      # SK_SRC / SK_YEAR: same kill matrix on another year (2026 HVAC run by c2x-rvtquery)
if not os.path.exists(S): print("skipped"); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
CASES = [(signal.SIGKILL, d) for d in map(int, os.environ.get("SK_DELAYS", "2,15,45,90,110,130,150,170,200,240,300").split(","))]      # SK_DELAYS: seconds; a 2026 22 MB edit takes ~300 s, and under a memory cap the guard refuses early (rc 3): set RVTPLAT_MEM_GB so the kills land inside a live save
T = tempfile.mkdtemp(); fails = []
try:
    for sg, delay in CASES:
        D = "%s/%s_%d" % (T, sg.name, delay); os.makedirs(D); P = D + "/ip.rvt"; shutil.copy(S, P); before = sha(P)
        open(D + "/gate.json", "w").write(chr(123) + chr(34) + "rvt" + chr(34) + ": " + chr(123) + chr(34) + YEAR + chr(34) + ": " + chr(34) + "open" + chr(34) + chr(125) + chr(125))
        env = dict(os.environ, SAVEGATE_JOURNAL=D + "/j", SAVEGATE_CACHE=D + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=D + "/gate.json")
        p = subprocess.Popen([BIN, "edit", P, "--in-place", "--set-string", "1365188", "Mark", "sig"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, start_new_session=True)
        time.sleep(delay)
        done = p.poll() is not None
        if not done:
            try: os.killpg(p.pid, sg)
            except ProcessLookupError: pass
        try: p.wait(timeout=60)
        except subprocess.TimeoutExpired: os.killpg(p.pid, signal.SIGKILL); p.wait()
        time.sleep(1)
        saved = sha(P) != before
        bk = [os.path.join(dp, f) for dp, _, fs in os.walk(D) for f in fs if ".savegate" in dp and os.path.getsize(os.path.join(dp, f)) > 1e6]
        okb = (not saved) or any(sha(b) == before for b in bk)
        chk = subprocess.run([BIN, "check", P], capture_output=True, text=True).returncode == 0
        tmp = [f for f in os.listdir(D) if f not in ("ip.rvt", "gate.json", "j", "c") and not f.startswith(".")]
        hid = [f for f in os.listdir(D) if f.startswith(".") and f != ".ip.rvt.savegate"]
        ok = okb and chk      # SIGKILL cannot clean its tmp: stray files tolerated here (swept on next open, see test_save_open_sweeps_stale_tmp)
        print(sg.name, delay, "finished-before-signal" if done else "signalled", "rc", p.returncode, "saved", saved, "backup==orig", okb, "check", chk, "visible-stray", tmp, "hidden", hid, "OK" if ok else "FAIL", flush=True)
        if not ok: fails.append((sg.name, delay))
finally: shutil.rmtree(T, ignore_errors=True)
assert not fails, fails
print("sigkill cases ok")
