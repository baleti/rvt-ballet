"""c2x-rvtquery 52: a damaged backup must never be restored. After a real in-place edit (Autodesk 2024 HVAC sample, private copy) the backup is mutated (one flipped byte; truncated by 1 byte; emptied) and RESTORE must refuse, leaving the edited file byte-identical. A pristine backup restores the original bytes. Offline; skips when the sample is absent."""
import os, sys, shutil, hashlib, subprocess, tempfile
S = os.path.expanduser(os.environ.get("SK_SRC") or "~/rvtfix/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt"); YEAR = os.environ.get("SK_YEAR", "2024"); EID = os.environ.get("SK_ID", "1365188")
if not os.path.exists(S): print("skipped"); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sys.path.insert(0, os.path.expanduser("~/src/savegate")); from savegate import backup as B
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp(); fails = []
try:
    D = T + "/w"; os.makedirs(D); P = D + "/ip.rvt"; shutil.copy(S, P); orig = sha(P)
    open(D + "/gate.json", "w").write('{"rvt": {"%s": "open"}}' % YEAR)
    env = dict(os.environ, SAVEGATE_JOURNAL=D + "/j", SAVEGATE_CACHE=D + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=D + "/gate.json", RVTPLAT_MEM_GB=os.environ.get("RVTPLAT_MEM_GB", "8"))
    r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", EID, "Mark", "cb"], capture_output=True, text=True, env=env, timeout=1500)
    assert r.returncode == 0, (r.stdout + r.stderr)[-300:]
    edited = sha(P); assert edited != orig
    bp = B.list_backups(P)[0][1]; good = open(bp, "rb").read(); assert sha(bp) == orig
    size = len(good)
    for name, bad in (("flip_mid", good[:size // 2] + bytes([good[size // 2] ^ 1]) + good[size // 2 + 1:]), ("flip_first", bytes([good[0] ^ 0xff]) + good[1:]), ("flip_last", good[:-1] + bytes([good[-1] ^ 1])),
                      ("trunc1", good[:-1]), ("empty", b"")):
        open(bp, "wb").write(bad)
        try: B.restore(P, 0); out = "RESTORED"
        except BaseException as e: out = "refused:" + type(e).__name__
        same = sha(P) == edited
        print(name, out, "edited file untouched" if same else "EDITED FILE CHANGED", flush=True)
        if out == "RESTORED" or not same: fails.append(name)
    open(bp, "wb").write(good); B.restore(P, 0)
    if sha(P) != orig: fails.append("pristine_restore")
    print("pristine restore gives original:", sha(P) == orig)
finally: shutil.rmtree(T, ignore_errors=True)
assert not fails, fails
print("corrupt backup refused ok")
