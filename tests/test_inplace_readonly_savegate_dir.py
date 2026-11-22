"""c2x-rvtquery 32: in-place edit while the backup dir .savegate is read-only: either refused with the original intact, or saved with a complete backup of the original in the fallback cache dir (observed); never an overwrite without a backup. Env SK_SRC/SK_YEAR/SK_ID."""
import os, sys, shutil, hashlib, subprocess, tempfile, stat
S = os.path.expanduser(os.environ.get("SK_SRC") or "~/rvtfix/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt"); YEAR = os.environ.get("SK_YEAR", "2024"); EID = os.environ.get("SK_ID", "1365188")
if not os.path.exists(S): print("skipped"); sys.exit(0)
if os.geteuid() == 0: print("skipped (root ignores dir modes)"); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp(); sg = None
try:
    D = T + "/d"; os.makedirs(D); P = D + "/ip.rvt"; shutil.copy(S, P); before = sha(P)
    sg = D + "/.savegate"; os.makedirs(sg); os.chmod(sg, 0o500)
    open(D + "/gate.json", "w").write('{"rvt": {"%s": "open"}}' % YEAR)
    env = dict(os.environ, SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=D + "/gate.json", RVTPLAT_MEM_GB=os.environ.get("RVTPLAT_MEM_GB", "8"))
    r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", EID, "Mark", "ro"], capture_output=True, text=True, env=env, timeout=1500)
    out = (r.stdout + r.stderr)[-300:].replace("\n", " ")
    print("rc", r.returncode, out, flush=True)
    os.chmod(sg, 0o700)
    stray = [f for f in os.listdir(D) if f not in ("ip.rvt", "gate.json", ".savegate")]
    print("strays", stray, "backups", os.listdir(sg), flush=True)
    if sha(P) != before:
        # saved: acceptable ONLY if a complete backup of the original exists elsewhere/in sg
        bk = [os.path.join(dp, f) for base in (sg, T + "/c") for dp, _, fs in os.walk(base) for f in fs if not f.endswith(".part")]
        assert any(sha(b) == before for b in bk), "ESCAPE: original overwritten with no backup of it"
        print("saved; backup fell back to the cache dir and equals the original (ok)")
    else:
        assert r.returncode != 0, "rc 0 but nothing saved"
    assert subprocess.run([BIN, "check", P], capture_output=True).returncode == 0
    print("OK read-only backup dir")
finally:
    if sg and os.path.exists(sg): os.chmod(sg, 0o700)
    shutil.rmtree(T, ignore_errors=True)
