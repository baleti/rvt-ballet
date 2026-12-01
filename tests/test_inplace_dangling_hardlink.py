"""c1x-rvtsave 248: in-place edit of (a) a dangling symlink and (b) a file with a second hard link. (a) must fail with nothing created. (b) must either be
refused with both names untouched, or both names stay identical (divergence only with an explicit hard-link warning (current behaviour: this name replaced, other name keeps the old bytes, warned)). Skips when the seed is absent."""
import os, sys, subprocess, tempfile, shutil, hashlib
S = os.path.expanduser("~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte")
if not os.path.exists(S): print("skipped"); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp()
try:
    open(T + "/gate.json", "w").write('{"rvt": {"2024": "open"}}')
    env = dict(os.environ, RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=T + "/gate.json", SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c", RVTPLAT_MEM_GB="3", RVT_CORE_NOCACHE="1")
    run = lambda p: subprocess.run([BIN, "edit", p, "--in-place", "--set-string", "24", "Comments", "xs"], capture_output=True, text=True, env=env, timeout=1500)
    D = T + "/dang.rte"; os.symlink(T + "/nowhere.rte", D)
    r = run(D); print("dangling rc", r.returncode, (r.stdout + r.stderr)[-120:].replace("\n", " "))
    assert r.returncode != 0 and not os.path.exists(T + "/nowhere.rte"), "dangling symlink: target created or accepted"
    A = T + "/a.rte"; B = T + "/b.rte"; shutil.copy(S, A); os.link(A, B); h0 = sha(A)
    r = run(A); print("hardlink rc", r.returncode, (r.stdout + r.stderr)[-120:].replace("\n", " "))
    assert r.returncode != 0 and sha(A) == h0 and sha(B) == h0, "hardlinked source must be refused with both names untouched"
    r2 = subprocess.run([BIN, "edit", A, "--in-place", "--set-string", "24", "Comments", "xs"], capture_output=True, text=True, env=dict(env, RVTBALLET_ALLOW_HARDLINKS="1"), timeout=1500); print("override rc", r2.returncode, (r2.stdout + r2.stderr)[-100:].replace("\n", " "))
    print("ok", "accepted" if r.returncode == 0 else "refused", "same inode" if os.stat(A).st_ino == os.stat(B).st_ino else "split inode")
finally: shutil.rmtree(T, ignore_errors=True)
