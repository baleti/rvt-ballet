"""c2x-rvtwrite2 218: in-place edit when the SOURCE file is chmod 444 (a) in a writable dir, (b) in a read-only dir (555). Allowed: clean refusal with the original byte-identical and no strays, or a save whose backup equals the original and whose output passes `rvt-ballet check`. Never a torn file, never an overwrite without a backup. Prints which one was observed. Env SK_SRC/SK_YEAR/SK_ID. Public sample only (skips if absent)."""
import os, sys, shutil, hashlib, subprocess, tempfile
S = os.path.expanduser(os.environ.get("SK_SRC") or "~/rvtfix/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt"); YEAR = os.environ.get("SK_YEAR", "2024"); EID = os.environ.get("SK_ID", "1365188")
if not os.path.exists(S): print("skipped"); sys.exit(0)
if os.geteuid() == 0: print("skipped (root ignores modes)"); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp(); dirs = []
try:
    for kind, dmode in (("ro-file", 0o700), ("ro-file-ro-dir", 0o500)):
        D = T + "/" + kind; os.makedirs(D); P = D + "/ro.rvt"; shutil.copy(S, P); before = sha(P)
        open(D + "/gate.json", "w").write('{"rvt": {"%s": "open"}}' % YEAR)
        os.chmod(P, 0o444); os.chmod(D, dmode); dirs.append(D)
        env = dict(os.environ, SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c" + kind, RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=D + "/gate.json", RVTPLAT_MEM_GB=os.environ.get("RVTPLAT_MEM_GB", "8"))
        r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", EID, "Mark", "rosrc"], capture_output=True, text=True, env=env, timeout=1500)
        print(kind, "rc", r.returncode, (r.stdout + r.stderr)[-250:].replace("\n", " "), flush=True)
        os.chmod(D, 0o700)
        stray = [f for f in os.listdir(D) if f not in ("ro.rvt", "gate.json", ".savegate")]
        assert not stray, kind + ": stray files " + str(stray)
        if sha(P) != before:
            bk = [os.path.join(dp, f) for base in (D + "/.savegate", T + "/c" + kind) if os.path.isdir(base) for dp, _, fs in os.walk(base) for f in fs if not f.endswith(".part")]
            assert any(sha(b) == before for b in bk), kind + ": ESCAPE: read-only original overwritten with no backup of it"
            assert subprocess.run([BIN, "check", P], capture_output=True).returncode == 0, kind + ": saved output fails check"
            print(kind, "OBSERVED: saved (read-only bit not honoured), backup equals original, output checks")
        else:
            assert r.returncode != 0, kind + ": rc 0 but nothing saved"
            print(kind, "OBSERVED: refused, original intact")
    print("OK read-only source")
finally:
    for d in dirs:
        try: os.chmod(d, 0o700)
        except OSError: pass
    shutil.rmtree(T, ignore_errors=True)
