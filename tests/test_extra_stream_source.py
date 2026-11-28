"""c1x-rvtmatrix 144c: source with an UNKNOWN extra root stream (reader ignores it): SAVE AS and --in-place must either refuse cleanly (source untouched) or keep the stream byte-identical. Synthetic: 2024 cols2 scene + stream (a copy of TransmissionData) added with write-lab cfb.add_stream."""
import os, sys, shutil, hashlib, subprocess, tempfile
S = os.path.expanduser("~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte")
if not os.path.exists(S): print("skipped"); sys.exit(0)
sys.path.insert(0, os.path.expanduser("~/rvt-research/write-lab")); import cfb, olefile
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
_o = olefile.OleFileIO(S); PAY = _o.openstream("TransmissionData").read(); _o.close()      # a valid Revit-shaped stream under an unknown name
T = tempfile.mkdtemp(); fails = []
try:
    P = T + "/x.rvt"; c = cfb.CFB(open(S, "rb").read()); cfb.add_stream(c, "", "ZZExtraUnknown", PAY); cfb.write(c, P)
    assert olefile.OleFileIO(P).openstream("ZZExtraUnknown").read() == PAY
    open(T + "/gate.json", "w").write('{"rvt": {"2024": "open"}}')
    env = dict(os.environ, SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=T + "/gate.json", RVTPLAT_MEM_GB="3", RVT_CORE_NOCACHE="1")
    def kept(p):
        try: return olefile.OleFileIO(p).openstream("ZZExtraUnknown").read() == PAY
        except Exception: return False
    h0 = sha(P); D = T + "/out.rvt"
    r = subprocess.run([BIN, "edit", P, "-o", D, "--set-string", "24", "Comments", "xs"], capture_output=True, text=True, env=env, timeout=1500)
    print("saveas rc", r.returncode, (r.stdout + r.stderr)[-200:].replace("\n", " "), "extra kept:", os.path.exists(D) and kept(D), flush=True)
    if r.returncode == 0: assert kept(D), "extra stream silently dropped on SAVE AS"
    else: assert not os.path.exists(D)
    assert sha(P) == h0
    r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", "24", "Comments", "xs"], capture_output=True, text=True, env=env, timeout=1500)
    print("inplace rc", r.returncode, (r.stdout + r.stderr)[-200:].replace("\n", " "), "extra kept:", kept(P), flush=True)
    if r.returncode == 0: assert kept(P), "extra stream dropped by SAVE!"
    else: assert sha(P) == h0
finally: shutil.rmtree(T, ignore_errors=True)
print("extra stream ok")
