"""c1x-rvtsave 269: orphan .sgtmp files from a killed save. A later in-place save of the SAME file removes its own orphans; a young temp that belongs to
another document in the same directory is left alone; the saved file itself is never confused with a temp."""
import os, sys, subprocess, tempfile, shutil, hashlib
S = os.path.expanduser("~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte")
if not os.path.exists(S): print("skipped"); sys.exit(0)
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.expanduser("~/src/savegate"))
from savegate import atomic
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
T = tempfile.mkdtemp()
try:
    open(T + "/gate.json", "w").write('{"rvt": {"2024": "open"}}')
    env = dict(os.environ, RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=T + "/gate.json", SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c", RVTPLAT_MEM_GB="3", RVT_CORE_NOCACHE="1")
    D = T + "/d"; os.mkdir(D); F = D + "/m.rte"; shutil.copy(S, F); h0 = sha(F)
    own = os.path.join(D, atomic._temp_prefix(F) + "ORPHAN1.sgtmp"); other = os.path.join(D, atomic._temp_prefix(D + "/zzz.rte") + "ORPHAN2.sgtmp")
    open(own, "wb").write(b"x" * 1000); open(other, "wb").write(b"y" * 1000)
    r = subprocess.run([os.path.join(HERE, "..", "rvt-ballet"), "edit", F, "--in-place", "--set-string", "24", "Comments", "xs"], capture_output=True, text=True, env=env, timeout=1500)
    print("rc", r.returncode, (r.stdout + r.stderr)[-100:].replace("\n", " "))
    assert r.returncode == 0 and sha(F) != h0, "save did not land"
    print("own orphan removed:", not os.path.exists(own), "| other doc temp kept:", os.path.exists(other))
    assert not os.path.exists(own), "orphan temp of the saved file survived the save"
    assert os.path.exists(other), "a young temp of another document was deleted"
    print("ok")
finally: shutil.rmtree(T, ignore_errors=True)
