"""c2x-rvtquery 35: in-place edit of files with awkward names (trailing space, 200+ char name, newline in name): each must either save cleanly (verified, check ok, backup == original) or be refused with the original byte-identical; never damage. Env SK_SRC/SK_YEAR/SK_ID."""
import os, sys, shutil, hashlib, subprocess, tempfile
S = os.path.expanduser(os.environ.get("SK_SRC") or "~/rvtfix/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt"); YEAR = os.environ.get("SK_YEAR", "2024"); EID = os.environ.get("SK_ID", "1365188")
if not os.path.exists(S): print("skipped"); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sys.path.insert(0, os.path.expanduser("~/src/savegate")); from savegate import backup as B
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp(); fails = []
try:
    for tag, nm in (("trailing-space", "m .rvt "), ("long", "L" * 200 + ".rvt"), ("newline", "a\nb.rvt")):
        D = T + "/" + tag; os.makedirs(D); P = D + "/" + nm; shutil.copy(S, P); before = sha(P)
        open(D + "/gate.json", "w").write('{"rvt": {"%s": "open"}}' % YEAR)
        env = dict(os.environ, SAVEGATE_JOURNAL=D + "/j", SAVEGATE_CACHE=D + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=D + "/gate.json", RVTPLAT_MEM_GB=os.environ.get("RVTPLAT_MEM_GB", "8"))
        r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", EID, "Mark", "nm"], capture_output=True, text=True, env=env, timeout=1500)
        print(tag, "rc", r.returncode, (r.stdout + r.stderr)[-140:].replace("\n", " "), flush=True)
        if r.returncode == 0:
            lb = B.list_backups(P); ok = sha(P) != before and bool(lb) and sha(lb[0][1]) == before and subprocess.run([BIN, "check", P], capture_output=True).returncode == 0
        else: ok = sha(P) == before
        print(tag, "OK" if ok else "FAIL", flush=True)
        if not ok: fails.append(tag)
finally: shutil.rmtree(T, ignore_errors=True)
assert not fails, fails
print("odd names ok")
