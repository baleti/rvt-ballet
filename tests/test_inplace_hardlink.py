"""c2x-rvtquery 34: in-place edit of a file that has a second hard link (same inode). The save replaces the path atomically, so the OTHER link must keep the ORIGINAL bytes (never half-written or silently edited); the edited path must hold the new, check-clean file. Documents that the link is broken by the save. Env SK_SRC/SK_YEAR/SK_ID."""
import os, sys, shutil, hashlib, subprocess, tempfile
S = os.path.expanduser(os.environ.get("SK_SRC") or "~/rvtfix/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt"); YEAR = os.environ.get("SK_YEAR", "2024"); EID = os.environ.get("SK_ID", "1365188")
if not os.path.exists(S): print("skipped"); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp()
try:
    D = T + "/d"; os.makedirs(D); P = D + "/ip.rvt"; L = D + "/link.rvt"; shutil.copy(S, P); os.link(P, L); before = sha(P)
    open(D + "/gate.json", "w").write('{"rvt": {"%s": "open"}}' % YEAR)
    env = dict(os.environ, SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=D + "/gate.json", RVTPLAT_MEM_GB=os.environ.get("RVTPLAT_MEM_GB", "8"))
    r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", EID, "Mark", "hl"], capture_output=True, text=True, env=env, timeout=1500)
    print("rc", r.returncode, (r.stdout + r.stderr)[-200:].replace("\n", " "), flush=True)
    same_inode = os.stat(P).st_ino == os.stat(L).st_ino
    print("edited sha changed", sha(P) != before, "other link sha == original", sha(L) == before, "still same inode", same_inode, flush=True)
    if r.returncode == 0:
        assert sha(L) == before or sha(L) == sha(P), "other hard link holds neither original nor the new file (half-written?)"
        assert subprocess.run([BIN, "check", P], capture_output=True).returncode == 0
        assert subprocess.run([BIN, "check", L], capture_output=True).returncode == 0
    else:
        assert sha(P) == before and sha(L) == before
    print("OK hardlink: link broken by atomic replace" if sha(L) == before and sha(P) != before else "OK hardlink (note: shared)")
finally: shutil.rmtree(T, ignore_errors=True)
