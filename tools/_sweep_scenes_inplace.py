"""c4x-rvtmatrix 293: in-place Comments edit on every synthetic 2024 classtests scene (copy in tmp): outcome per scene (saved/refused), check clean, backup==orig, no debris."""
import os, sys, glob, subprocess, tempfile, shutil, hashlib, json
sys.path.insert(0, os.path.expanduser("~/src/savegate")); from savegate import backup as B
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
res = {}
for S in sorted(glob.glob(os.path.expanduser("~/rvt-research/write-lab/scenes/classtests/" + os.environ.get("SWEEP_YEAR", "2024") + "_*.rte"))):
    n = os.path.basename(S); T = tempfile.mkdtemp()
    try:
        P = T + "/m.rte"; shutil.copy(S, P); h0 = sha(P); open(T + "/g.json", "w").write('{"rvt": {"%s": "open"}}' % os.environ.get("SWEEP_YEAR", "2024") + '')
        env = dict(os.environ, RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=T + "/g.json", RVTPLAT_MEM_GB="3", RVT_CORE_NOCACHE="1", SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c")
        sys.path.insert(0, os.path.expanduser("~/rvt-research")); import rvt_params
        d = rvt_params.params(S); cands = [e for e, v in d.items() if isinstance(v.get("params", v).get("Comments"), str)][:3]
        r = None
        for eid in cands:
            r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", str(eid), "Comments", "sw"], capture_output=True, text=True, env=env, timeout=1500, cwd=T)
            if r.returncode == 0: break
        if r is None: res[n] = "no candidates"; print(n, res[n], flush=True); continue
        if r.returncode == 0:
            lb = B.list_backups(P); ok = bool(lb) and sha(lb[0][1]) == h0 and sha(P) != h0 and subprocess.run([BIN, "check", P], capture_output=True, env=env).returncode == 0
            res[n] = "SAVED ok" if ok else "SAVED BAD"
            if os.environ.get("KEEP_DIR"): os.makedirs(os.environ["KEEP_DIR"], exist_ok=True); shutil.copy(P, os.path.join(os.environ["KEEP_DIR"], n))
        else: res[n] = "refused rc%d %s n=%d: %s" % (r.returncode, "orig intact" if sha(P) == h0 else "ORIG CHANGED", len(cands), (r.stdout + r.stderr).strip()[-120:].replace(chr(10), " "))
        print(n, res[n], flush=True)
    finally: shutil.rmtree(T, ignore_errors=True)
bad = [k for k, v in res.items() if "BAD" in v or "CHANGED" in v]
print("scenes", len(res), "bad", len(bad), bad)
