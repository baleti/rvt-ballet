"""c1x-rvtmatrix 163c: in-place edit of a file that itself lives inside .savegate (an old backup): the save must either be refused with the file
intact, or succeed with a complete backup of the original kept somewhere else; never overwrite with no backup, never leave debris. Autodesk sample, offline."""
import os, sys, shutil, hashlib, subprocess, tempfile
S = os.path.expanduser(os.environ.get("SK_SRC") or "~/rvtfix/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt"); YEAR = os.environ.get("SK_YEAR", "2024"); EID = os.environ.get("SK_ID", "1365188")
if not os.path.exists(S): print("skipped"); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp()
try:
    D = T + "/d"; sg = D + "/.savegate"; os.makedirs(sg); P = sg + "/old.rvt"; shutil.copy(S, P); before = sha(P)
    open(D + "/gate.json", "w").write('{"rvt": {"%s": "open"}}' % YEAR)
    env = dict(os.environ, SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=D + "/gate.json", RVTPLAT_MEM_GB=os.environ.get("RVTPLAT_MEM_GB", "8"))
    r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", EID, "Mark", "sg"], capture_output=True, text=True, env=env, timeout=1500)
    print("rc", r.returncode, (r.stdout + r.stderr)[-300:].replace("\n", " "), flush=True)
    if sha(P) != before:
        bk = [os.path.join(dp, f) for base in (sg, T + "/c") for dp, _, fs in os.walk(base) for f in fs if not f.endswith(".part") and os.path.join(dp, f) != P]
        assert any(sha(b) == before for b in bk), "ESCAPE: source inside .savegate overwritten with no separate backup of the original"
        print("saved, separate complete backup exists (ok)")
    else:
        assert r.returncode != 0, "rc 0 but nothing saved"
    assert subprocess.run([BIN, "check", P], capture_output=True).returncode == 0
    stray = [f for f in os.listdir(sg) if f.endswith((".tmp", ".part", ".sgtmp"))]
    assert not stray, stray
    print("OK source inside .savegate")
finally:
    shutil.rmtree(T, ignore_errors=True)
