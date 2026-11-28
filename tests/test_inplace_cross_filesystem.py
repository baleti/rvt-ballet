"""c1x-rvtmatrix 152c: source on /dev/shm (tmpfs) while the journal and cache live on another filesystem: in-place edit succeeds (or refuses cleanly), backup equals the original, restore returns the original, no debris on either filesystem. Synthetic 2024 scene (write-lab); skips if absent."""
import os, sys, subprocess, tempfile, shutil, hashlib
S = os.path.expanduser("~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte")
if not os.path.exists(S): print("skipped"); sys.exit(0)
sys.path.insert(0, os.path.expanduser("~/src/savegate")); from savegate import backup as B
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
if not os.path.isdir("/dev/shm") or os.stat("/dev/shm").st_dev == os.stat(tempfile.gettempdir()).st_dev: print("skipped: no second filesystem"); sys.exit(0)
T = tempfile.mkdtemp(dir="/dev/shm"); J = tempfile.mkdtemp()
try:
    P = T + "/ip.rte"; shutil.copy(S, P); h0 = sha(P); open(T + "/gate.json", "w").write('{"rvt": {"2024": "open"}}')
    env = dict(os.environ, SAVEGATE_JOURNAL=J + "/j", SAVEGATE_CACHE=J + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=T + "/gate.json", RVTPLAT_MEM_GB="3", RVT_CORE_NOCACHE="1")
    r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", "24", "Comments", "xs"], capture_output=True, text=True, env=env, timeout=1500)
    print("rc", r.returncode, (r.stdout + r.stderr)[-150:].replace("\n", " "))
    if r.returncode != 0: assert sha(P) == h0, "refused but file changed"; print("refused cleanly"); sys.exit(0)
    lb = B.list_backups(P); assert len(lb) == 1 and sha(lb[0][1]) == h0, "backup list wrong: %r" % (lb,)
    assert subprocess.run([BIN, "check", P], capture_output=True, env=env).returncode == 0
    os.environ["SAVEGATE_JOURNAL"] = J + "/j"; os.environ["SAVEGATE_CACHE"] = J + "/c"; lb = B.list_backups(P); assert len(lb) == 1 and sha(lb[0][1]) == h0; B.restore(P, 0); assert sha(P) == h0, "restore did not return the original (stale .part used?)"
    left = sorted(x for x in os.listdir(T) if x not in ("gate.json", ".savegate", "ip.rte")); assert not left, left
finally: shutil.rmtree(T, ignore_errors=True); shutil.rmtree(J, ignore_errors=True)
print("cross filesystem ok")
