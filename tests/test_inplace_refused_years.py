"""c4x-rvtwrite2 128: in-place SAVE! on a Revit 2017/2018 Autodesk sample (years the writer refuses) is refused with a clear message, original byte-identical, no strays; also with the gate forced open for that year."""
import os, sys, glob, shutil, hashlib, subprocess, tempfile
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp(); n = 0
try:
    for y in ("2017", "2018"):
        c = sorted(glob.glob(os.path.expanduser("~/rvt-research/corpus/%s/*.rvt" % y)))
        if not c: print("skipped", y); continue
        for gate in ("default", "open"):
            D = tempfile.mkdtemp(dir=T); P = D + "/m.rvt"; shutil.copy(c[0], P); b = sha(P)
            env = dict(os.environ, SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c", RVTBALLET_ALLOW_OVERWRITE="1")
            if gate == "open":
                open(D + "/g.json", "w").write('{"rvt": {"%s": "open"}}' % y); env["SAVEGATE_GATE"] = D + "/g.json"
            r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", "23", "Mark", "x"], capture_output=True, text=True, env=env, timeout=900)
            out = r.stdout + r.stderr
            assert sha(P) == b, y + " " + gate + ": ORIGINAL CHANGED"
            assert "refused" in out and "cannot be saved" in out and "not touched" in out, out[-300:]
            assert sorted(os.listdir(D)) == sorted(["m.rvt"] + (["g.json"] if gate == "open" else [])), os.listdir(D)
            n += 1
    print("OK in-place refused years", n, "cases")
finally: shutil.rmtree(T, ignore_errors=True)
