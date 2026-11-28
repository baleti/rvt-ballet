"""c1x-rvtmatrix 149c: .savegate beside the target is a regular file, or a dangling symlink: in-place edit must refuse cleanly (original byte-identical, no new debris) or succeed with a backup equal to the original. Synthetic 2024 scene (write-lab); skips if absent."""
import os, sys, subprocess, tempfile, shutil, hashlib
S = os.path.expanduser("~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte")
if not os.path.exists(S): print("skipped"); sys.exit(0)
sys.path.insert(0, os.path.expanduser("~/src/savegate")); from savegate import backup as B
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
fails = []
for kind in ("file", "dangling_symlink"):
    T = tempfile.mkdtemp()
    try:
        P = T + "/ip.rte"; shutil.copy(S, P); h0 = sha(P); open(T + "/gate.json", "w").write('{"rvt": {"2024": "open"}}')
        if kind == "file": open(T + "/.savegate", "w").write("not a directory")
        else: os.symlink(T + "/nowhere/missing", T + "/.savegate")
        env = dict(os.environ, SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=T + "/gate.json", RVTPLAT_MEM_GB="3", RVT_CORE_NOCACHE="1")
        os.environ["SAVEGATE_JOURNAL"] = T + "/j"; os.environ["SAVEGATE_CACHE"] = T + "/c"      # list_backups must look where the CLI wrote the fallback backup
        r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", "24", "Comments", "xs"], capture_output=True, text=True, env=env, timeout=1500)
        print(kind, "rc", r.returncode, (r.stdout + r.stderr)[-170:].replace("\n", " "), flush=True)
        ok = True
        if r.returncode != 0:
            ok &= sha(P) == h0
            debris = sorted(x for x in os.listdir(T) if x not in ("gate.json", "j", "c", ".savegate", "ip.rte")); ok &= not debris
            print(kind, "refused; original intact:", sha(P) == h0, "debris:", debris)
        else:
            lb = B.list_backups(P); ok &= bool(lb) and sha(lb[0][1]) == h0
            ok &= subprocess.run([BIN, "check", P], capture_output=True, env=env).returncode == 0
            print(kind, "succeeded; backup == original:", bool(lb) and sha(lb[0][1]) == h0)
        if not ok: fails.append(kind)
    finally: shutil.rmtree(T, ignore_errors=True)
assert not fails, fails
print("hostile savegate dir ok")
