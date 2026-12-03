"""c2x-rvtdiff 115 (extends test_inplace_two_saves_chain): after two in-place saves s0->s1->s2, backups are [s1, s0]; restore(0) returns exactly s1, then restore(1 of the new list) can reach s0; each restore leaves rvt-ballet check clean and keeps a safety backup of the replaced file. Synthetic, offline.
Original 291: two different in-place edits in a row on the synthetic 2024 scene (Comments 'xs' then 'xt'): after each save `rvt-ballet check` is clean, the newest backup equals the
state before that save (backup chain intact), readback shows the new value, the file differs from the previous state. Synthetic, offline."""
import os, sys, subprocess, tempfile, shutil, hashlib
S = os.path.expanduser("~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte")
if not os.path.exists(S): print("skipped"); sys.exit(0)
sys.path.insert(0, os.path.expanduser("~/src/savegate")); from savegate import backup as B
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp()
try:
    P = T + "/m.rte"; shutil.copy(S, P); open(T + "/gate.json", "w").write('{"rvt": {"2024": "open"}}')
    env = dict(os.environ, RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=T + "/gate.json", RVTPLAT_MEM_GB="3", RVT_CORE_NOCACHE="1", SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c")
    s0 = sha(P); H = [s0]
    for v in ("xs", "xt"):
        r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", "24", "Comments", v], capture_output=True, text=True, env=env, timeout=1500, cwd=T)
        assert r.returncode == 0, r.stderr[-300:]
        H.append(sha(P))
    assert len(set(H)) == 3, "states not distinct"
    lb = B.list_backups(P); assert [sha(x[1]) for x in lb[:2]] == [H[1], H[0]], "backup order wrong"
    B.restore(P, 0); assert sha(P) == H[1], "restore(0) != state before 2nd save"
    chk = lambda: subprocess.run([BIN, "check", P], capture_output=True, env=env).returncode == 0
    assert chk(), "check failed after restore 0"
    assert any(sha(x[1]) == H[2] for x in B.list_backups(P)), "safety backup of the replaced (s2) file missing"
    k = next(i for i, x in enumerate(B.list_backups(P)) if sha(x[1]) == H[0]); B.restore(P, k); assert sha(P) == H[0], "s0 not recoverable"
    assert chk(), "check failed after restore s0"
    assert any(sha(x[1]) == H[1] for x in B.list_backups(P)), "safety backup of s1 missing"
    left = sorted(x for x in os.listdir(T) if x not in ("m.rte", "gate.json", "j", "c", ".savegate")); assert not left, left
    print("two saves restore chain ok")
finally: shutil.rmtree(T, ignore_errors=True)
