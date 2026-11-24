"""c4x-rvtmatrix 222: two in-place SAVE! processes started at the same time on the SAME file, different edits (Mark on two elements). Allowed: both saved one after the other (second sees first), or one refused. Required: the final file passes `rvt-ballet check`, equals neither a torn mix nor loses the original (some backup equals the original bytes), and no stray temp files. Env SK_SRC/SK_YEAR/SK_ID/SK_ID2. Public sample only."""
import os, sys, shutil, hashlib, subprocess, tempfile
S = os.path.expanduser(os.environ.get("SK_SRC") or "~/rvtfix/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt"); YEAR = os.environ.get("SK_YEAR", "2024")
E1 = os.environ.get("SK_ID", "1365188"); E2 = os.environ.get("SK_ID2", "1366142")
if not os.path.exists(S): print("skipped"); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp()
try:
    P = T + "/ip.rvt"; shutil.copy(S, P); before = sha(P); open(T + "/gate.json", "w").write('{"rvt": {"%s": "open"}}' % YEAR)
    env = dict(os.environ, SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=T + "/gate.json", RVTPLAT_MEM_GB=os.environ.get("RVTPLAT_MEM_GB", "8"))
    ps = [subprocess.Popen([BIN, "edit", P, "--in-place", "--set-string", e, "Mark", "r" + e[-2:]], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env) for e in (E1, E2)]
    outs = [(p.communicate(timeout=1500)[0], p.returncode) for p in ps]
    for o, rc in outs: print("rc", rc, o[-220:].replace("\n", " "), flush=True)
    assert subprocess.run([BIN, "check", P], capture_output=True).returncode == 0, "ESCAPE: final file fails check after racing saves"
    bk = [os.path.join(dp, f) for base in (T + "/.savegate", T + "/c") if os.path.isdir(base) for dp, _, fs in os.walk(base) for f in fs if not f.endswith(".part")]
    if sha(P) != before: assert any(sha(b) == before for b in bk), "ESCAPE: file changed and no backup equals the original"
    ok = [rc for _, rc in outs if rc == 0]; print("winners", len(ok), "final changed", sha(P) != before)
    assert ok or sha(P) == before, "both refused but file changed"
    stray = [f for f in os.listdir(T) if f not in ("ip.rvt", "gate.json", "j", "c", ".savegate")]; assert not stray, "stray files " + str(stray)
    print("OK two racing in-place savers")
finally:
    shutil.rmtree(T, ignore_errors=True)
