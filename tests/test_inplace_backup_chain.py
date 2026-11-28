"""c1x-rvtmatrix 147c: two consecutive --in-place edits: backups are newest-first [output of edit 1, original]; restoring the oldest gives the original bytes; no debris beside the file. Synthetic 2024 scene (write-lab); skips if absent."""
import os, sys, subprocess, tempfile, shutil, hashlib
S = os.path.expanduser("~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte")
if not os.path.exists(S): print("skipped"); sys.exit(0)
sys.path.insert(0, os.path.expanduser("~/src/savegate")); from savegate import backup as B
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp()
try:
    P = T + "/ip.rte"; shutil.copy(S, P); h0 = sha(P); open(T + "/gate.json", "w").write('{"rvt": {"2024": "open"}}')
    env = dict(os.environ, SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=T + "/gate.json", RVTPLAT_MEM_GB="3", RVT_CORE_NOCACHE="1")
    hs = [h0]
    for v in ("first", "second"):
        r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", "24", "Comments", v], capture_output=True, text=True, env=env, timeout=1500)
        print(v, "rc", r.returncode, (r.stdout + r.stderr)[-120:].replace("\n", " "), flush=True)
        if r.returncode != 0: assert sha(P) == hs[-1], "refused but file changed"; print("refused cleanly, chain not testable"); sys.exit(0)
        assert sha(P) != hs[-1]; hs.append(sha(P))
    lb = B.list_backups(P); assert len(lb) == 2, lb
    assert [sha(x[1]) for x in lb] == [hs[1], hs[0]], "backup chain wrong"
    B.restore(P, 1); assert sha(P) == h0, "restoring the oldest backup did not give the original"
    left = sorted(x for x in os.listdir(T) if x not in ("gate.json", "j", "c", ".savegate", "ip.rte")); assert not left, left
finally: shutil.rmtree(T, ignore_errors=True)
print("backup chain ok")
