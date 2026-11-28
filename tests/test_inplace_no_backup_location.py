"""c1x-rvtmatrix 150c: no writable backup location (.savegate and the cache dir both read-only): in-place edit must refuse BEFORE touching the original (no backup = no overwrite): file byte-identical, mtime unchanged, no debris. Synthetic 2024 scene (write-lab); skips if absent; skips as root."""
import os, sys, subprocess, tempfile, shutil, hashlib, stat
S = os.path.expanduser("~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte")
if not os.path.exists(S) or os.geteuid() == 0: print("skipped"); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp()
try:
    P = T + "/ip.rte"; shutil.copy(S, P); h0 = sha(P); m0 = os.stat(P).st_mtime_ns; open(T + "/gate.json", "w").write('{"rvt": {"2024": "open"}}')
    os.makedirs(T + "/j")
    for d in (T + "/.savegate", T + "/c"): os.makedirs(d); os.chmod(d, 0o555)      # journal stays writable: isolate the BACKUP path
    env = dict(os.environ, SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=T + "/gate.json", RVTPLAT_MEM_GB="3", RVT_CORE_NOCACHE="1")
    r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", "24", "Comments", "xs"], capture_output=True, text=True, env=env, timeout=1500)
    print("rc", r.returncode, (r.stdout + r.stderr)[-250:].replace("\n", " "))
    assert sha(P) == h0 or r.returncode == 0, "refused but the original changed"
    if r.returncode == 0:
        left = [x for x in os.listdir(T + "/.savegate") + os.listdir(T + "/c")]; assert left, "overwrote the original with NO backup anywhere"
        print("succeeded, backup exists:", left)
    else:
        assert sha(P) == h0 and os.stat(P).st_mtime_ns == m0, "original touched"
        debris = sorted(x for x in os.listdir(T) if x not in ("gate.json", "j", "c", ".savegate", "ip.rte")); assert not debris, debris
finally:
    for d in (T + "/.savegate", T + "/c"):
        try: os.chmod(d, 0o755)
        except OSError: pass
    shutil.rmtree(T, ignore_errors=True)
# journal dir unwritable: the refusal must blame the directory, not the file or build
T = tempfile.mkdtemp()
try:
    P = T + "/ip.rte"; shutil.copy(S, P); h0 = sha(P); open(T + "/gate.json", "w").write('{"rvt": {"2024": "open"}}'); os.makedirs(T + "/j"); os.chmod(T + "/j", 0o555)
    env = dict(os.environ, SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=T + "/gate.json", RVTPLAT_MEM_GB="3", RVT_CORE_NOCACHE="1")
    r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", "24", "Comments", "xs"], capture_output=True, text=True, env=env, timeout=1500)
    out = r.stdout + r.stderr; print("journal rc", r.returncode, out[-220:].replace("\n", " "))
    assert r.returncode == 3 and sha(P) == h0 and "cannot be saved by this build" not in out and "journal" in out, out[-300:]
finally:
    os.chmod(T + "/j", 0o755); shutil.rmtree(T, ignore_errors=True)
print("no backup location ok")
