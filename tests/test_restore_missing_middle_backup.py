"""c2x-rvtquery 53: three chained in-place edits (Autodesk 2024 HVAC sample, private copy) make backups B0 (state before edit 3), B1 (before edit 2), B2 (original). The MIDDLE backup file is deleted: the list must shrink to the two remaining complete backups, restore of the oldest must give the original bytes (restore of the newest is not exercised here); never a wrong file, never an exception other than a clean refusal. Offline; skips when the sample is absent."""
import os, sys, shutil, hashlib, subprocess, tempfile
S = os.path.expanduser(os.environ.get("SK_SRC") or "~/rvtfix/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt"); YEAR = os.environ.get("SK_YEAR", "2024"); EID = os.environ.get("SK_ID", "1365188")
if not os.path.exists(S): print("skipped"); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sys.path.insert(0, os.path.expanduser("~/src/savegate")); from savegate import backup as B
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp(); fails = []
try:
    D = T + "/w"; os.makedirs(D); P = D + "/ip.rvt"; shutil.copy(S, P); orig = sha(P); states = [orig]
    open(D + "/gate.json", "w").write('{"rvt": {"%s": "open"}}' % YEAR)
    env = dict(os.environ, SAVEGATE_JOURNAL=D + "/j", SAVEGATE_CACHE=D + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=D + "/gate.json", RVTPLAT_MEM_GB=os.environ.get("RVTPLAT_MEM_GB", "8"))
    for k, val in enumerate(("m1", "m2", "m3")):
        r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", EID, "Mark", val if k == 0 else {1: "n2", 2: "o3"}[k]], capture_output=True, text=True, env=env, timeout=1500)
        assert r.returncode == 0, (k, (r.stdout + r.stderr)[-300:])
        states.append(sha(P))
    lb = B.list_backups(P); print("backups", len(lb), [sha(b[1])[:8] for b in lb], "expected", [s[:8] for s in reversed(states[:3])], flush=True)
    if len(lb) != 3 or [sha(b[1]) for b in lb] != list(reversed(states[:3])): fails.append("chain_precondition")
    else:
        os.remove(lb[1][1])
        lb2 = B.list_backups(P); print("after delete", len(lb2), flush=True)
        if [sha(b[1]) for b in lb2] != [states[2], states[0]]: fails.append("list_after_delete")
        B.restore(P, 1)
        if sha(P) != orig: fails.append("restore_oldest")
        print("oldest restore gives original:", sha(P) == orig, flush=True)
finally: shutil.rmtree(T, ignore_errors=True)
assert not fails, fails
print("missing middle backup ok")
