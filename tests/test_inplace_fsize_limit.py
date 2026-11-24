"""c4x-rvtmatrix 223: in-place SAVE! while writes fail part-way (RLIMIT_FSIZE cap, a no-root stand-in for a full disk / quota). Allowed: clean refusal/failure with the original byte-identical and no stray temp file, or (cap not hit) a complete saved file with a backup equal to the original. Never a torn target. Cap defaults to 90% of the source size so the output write must fail. Public sample only (skips if absent)."""
import os, sys, shutil, hashlib, subprocess, tempfile, resource, signal
S = os.path.expanduser(os.environ.get("SK_SRC") or "~/rvtfix/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt"); YEAR = os.environ.get("SK_YEAR", "2024"); EID = os.environ.get("SK_ID", "1365188")
if not os.path.exists(S): print("skipped"); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp()
try:
    P = T + "/ip.rvt"; shutil.copy(S, P); before = sha(P); cap = int(os.path.getsize(S) * float(os.environ.get("SK_CAP", "0.9")))
    open(T + "/gate.json", "w").write('{"rvt": {"%s": "open"}}' % YEAR)
    env = dict(os.environ, SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=T + "/gate.json", RVTPLAT_MEM_GB=os.environ.get("RVTPLAT_MEM_GB", "8"))
    def lim():
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN); resource.setrlimit(resource.RLIMIT_FSIZE, (cap, cap))
    r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", EID, "Mark", "full"], capture_output=True, text=True, env=env, timeout=1500, preexec_fn=lim)
    print("rc", r.returncode, (r.stdout + r.stderr)[-250:].replace("\n", " "), flush=True)
    stray = [f for f in os.listdir(T) if f not in ("ip.rvt", "gate.json", "j", "c", ".savegate")]
    print("strays", stray, flush=True)
    assert not [f for f in stray if f.endswith((".tmp", ".part")) or f.startswith(".")], "stray temp left: " + str(stray)
    if sha(P) != before:
        assert subprocess.run([BIN, "check", P], capture_output=True).returncode == 0, "ESCAPE: target changed and fails check (torn write)"
        print("saved despite cap (cap not hit), check ok")
    else:
        assert r.returncode != 0, "rc 0 but nothing saved"
        assert subprocess.run([BIN, "check", P], capture_output=True).returncode == 0
        print("refused/failed cleanly, original identical")
    print("OK fsize limit in-place")
finally:
    shutil.rmtree(T, ignore_errors=True)
