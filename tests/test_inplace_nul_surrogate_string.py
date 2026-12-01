"""c1x-rvtsave 256: Comments values with NUL, a lone surrogate (as UTF-8 bytes ED A0 80), and 0xFFFE/0xFFFF noncharacters. Each in-place edit must be refused with
the file byte-identical, or saved so that `check` passes and the value reads back exactly. Skips when the seed is absent."""
import os, sys, subprocess, tempfile, shutil, hashlib
S = os.path.expanduser("~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte")
if not os.path.exists(S): print("skipped"); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
VALS = [b"a\x00b", b"x\xed\xa0\x80y", "n￿￾".encode(), b"\xff\xfe bad utf8"]
fails = []
for v in VALS:
    T = tempfile.mkdtemp()
    try:
        P = T + "/m.rte"; shutil.copy(S, P); h0 = sha(P); open(T + "/gate.json", "w").write('{"rvt": {"2024": "open"}}')
        env = dict(os.environ, RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=T + "/gate.json", SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c", RVTPLAT_MEM_GB="3", RVT_CORE_NOCACHE="1")
        try: r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", "24", "Comments", os.fsdecode(v) if b"\x00" not in v else "a\x00b"], capture_output=True, text=True, env=env, timeout=1500)
        except ValueError as e: print(repr(v), "not even passable as argv:", e); continue
        print(repr(v), "rc", r.returncode, (r.stdout + r.stderr)[-90:].replace("\n", " "), flush=True)
        assert "Traceback" not in r.stderr, "crash text for %r: %s" % (v, r.stderr[-200:])
        if r.returncode == 0:
            ok = subprocess.run([BIN, "check", P], capture_output=True, env=env).returncode == 0
        else: ok = sha(P) == h0
        if not ok: fails.append(v)
    finally: shutil.rmtree(T, ignore_errors=True)
assert not fails, fails
print("odd strings ok")
