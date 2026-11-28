"""c1x-rvtmatrix 148c: a half-written backup (*.part, from a killed earlier save) in .savegate must not be listed or restored as a backup; the next in-place edit succeeds (or refuses cleanly) and its backup equals the original. Synthetic 2024 scene (write-lab); skips if absent."""
import os, sys, subprocess, tempfile, shutil, hashlib
S = os.path.expanduser("~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte")
if not os.path.exists(S): print("skipped"); sys.exit(0)
sys.path.insert(0, os.path.expanduser("~/src/savegate")); from savegate import backup as B
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp()
try:
    P = T + "/ip.rte"; shutil.copy(S, P); h0 = sha(P); open(T + "/gate.json", "w").write('{"rvt": {"2024": "open"}}')
    os.makedirs(T + "/.savegate"); fake = T + "/.savegate/ip.rte.29991231-235959-999-deadbeef.part"; open(fake, "wb").write(open(S, "rb").read()[:100000])
    assert not B.list_backups(P), "a .part file is listed as a backup"
    env = dict(os.environ, SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=T + "/gate.json", RVTPLAT_MEM_GB="3", RVT_CORE_NOCACHE="1")
    r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", "24", "Comments", "xs"], capture_output=True, text=True, env=env, timeout=1500)
    print("rc", r.returncode, (r.stdout + r.stderr)[-150:].replace("\n", " "))
    if r.returncode != 0: assert sha(P) == h0, "refused but file changed"; print("refused cleanly"); sys.exit(0)
    lb = B.list_backups(P); assert len(lb) == 1 and sha(lb[0][1]) == h0, "backup list wrong: %r" % (lb,)
    assert subprocess.run([BIN, "check", P], capture_output=True, env=env).returncode == 0
    B.restore(P, 0); assert sha(P) == h0, "restore did not return the original (stale .part used?)"
finally: shutil.rmtree(T, ignore_errors=True)
print("stale backup part ok")
