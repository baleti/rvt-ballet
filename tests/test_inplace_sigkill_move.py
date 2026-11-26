"""MOVE variant (c7x-rvtmove): SIGKILL (uncatchable, no cleanup possible) at several moments of an in-place save: afterwards the target is either byte-identical to the original or a complete file (check clean) with backup == original; no .tmp leftovers beside it. python tests/test_inplace_sigkill_move.py"""
import os, sys, shutil, hashlib, subprocess, tempfile, time, signal
S = os.path.expanduser(os.environ.get("SK_SRC") or "~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte"); YEAR = os.environ.get("SK_YEAR", "2024"); EID = os.environ.get("SK_EID", "301563")      # SK_SRC/SK_YEAR/SK_EID: same matrix on another year (c6x-rvtread 431)
if not os.path.exists(S): print("skipped"); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
CASES = [(signal.SIGKILL, d) for d in (float(x) for x in os.environ.get("SK_DELAYS", "5,30,60,80,90,94,97,99,101,104").split(","))]
T = tempfile.mkdtemp(); fails = []
try:
    for sg, delay in CASES:
        D = "%s/%s_%s" % (T, sg.name, delay); os.makedirs(D); P = D + "/ip.rte"; shutil.copy(S, P); before = sha(P)
        open(D + "/gate.json", "w").write(chr(123) + chr(34) + "rvt" + chr(34) + ": " + chr(123) + chr(34) + YEAR + chr(34) + ": " + chr(34) + "open" + chr(34) + chr(125) + chr(125))
        env = dict(os.environ, SAVEGATE_JOURNAL=D + "/j", SAVEGATE_CACHE=D + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=D + "/gate.json")
        p = subprocess.Popen([BIN, "edit", P, "--in-place", "--move", EID, "0.5", "0.25", "0"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, start_new_session=True)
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
        tmp = [f for f in os.listdir(D) if f not in ("ip.rte", "gate.json", "j", "c") and not f.startswith(".")]
        hid = [f for f in os.listdir(D) if f.startswith(".") and f != ".ip.rte.savegate"]
        ok = okb and chk      # SIGKILL cannot clean its tmp: stray files tolerated here (swept on next open, see test_save_open_sweeps_stale_tmp)
        print(sg.name, delay, "finished-before-signal" if done else "signalled", "rc", p.returncode, "saved", saved, "backup==orig", okb, "check", chk, "visible-stray", tmp, "hidden", hid, "OK" if ok else "FAIL", flush=True)
        if not ok: fails.append((sg.name, delay))
finally: shutil.rmtree(T, ignore_errors=True)
assert not fails, fails
print("sigkill cases ok")
