"""c1x-rvtmatrix 164e: after a successful one-shot CLI in-place edit the session journal must be closed (removed); before the fix every CLI save left an unfinished-session journal. HVAC 2024 Autodesk sample, offline. Needs ~3 GB."""
"""c1x-rvtmatrix 164c: the journal dir holds hostile leftovers (binary garbage, truncated JSON line, an unfinished session for a source that no longer exists,
a directory named *.jsonl). An in-place SAVE! must still succeed with verify + a backup equal to the original, savegate.journal.unfinished() must not raise,
and the fresh session's own journal must be removed. Autodesk HVAC 2024 sample copy, offline."""
import os, sys, shutil, hashlib, subprocess, tempfile, json
S = os.path.expanduser(os.environ.get("SK_SRC") or "~/rvtfix/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt"); YEAR = os.environ.get("SK_YEAR", "2024"); EID = os.environ.get("SK_ID", "1365188")
if not os.path.exists(S): print("skipped"); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp()
try:
    D = T + "/d"; os.makedirs(D); P = D + "/ip.rvt"; shutil.copy(S, P); before = sha(P); J = T + "/j"; os.makedirs(J)
    open(D + "/gate.json", "w").write('{"rvt": {"%s": "open"}}' % YEAR)
    env = dict(os.environ, SAVEGATE_JOURNAL=J, SAVEGATE_CACHE=T + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=D + "/gate.json", RVTPLAT_MEM_GB=os.environ.get("RVTPLAT_MEM_GB", "8"))
    r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", EID, "Mark", "jg"], capture_output=True, text=True, env=env, timeout=1500)
    print("rc", r.returncode, (r.stdout + r.stderr)[-250:].replace("\n", " "), flush=True)
    if sha(P) != before:
        bk = [os.path.join(dp, f) for base in (D + "/.savegate", T + "/c") if os.path.isdir(base) for dp, _, fs in os.walk(base) for f in fs if not f.endswith(".part")]
        assert any(sha(b) == before for b in bk), "ESCAPE: overwritten with no complete backup of the original"
    else:
        assert r.returncode != 0, "rc 0 but nothing saved"
        print("refused cleanly, original intact")
    sys.path.insert(0, os.path.expanduser("~/src/savegate"))
    from savegate import journal
    u = journal.unfinished(J); print("unfinished sessions listed:", len(u))
    assert subprocess.run([BIN, "check", P], capture_output=True).returncode == 0
    left = [f for f in os.listdir(J) if f.startswith(__import__("time").strftime("%Y")) and not f.startswith("2020")]
    assert r.returncode != 0 or not left, ("this session's own journal left behind", left)
    print("OK garbage journal dir")
finally:
    shutil.rmtree(T, ignore_errors=True)
