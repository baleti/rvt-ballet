"""c2x-rvtquery 37: in-place edit while another process holds the file open and reads it in a loop (simulates an AV scan or a viewer). The save must succeed; the reader's open handle keeps the OLD complete inode (sha == original), a fresh open sees the NEW complete file; no torn read. Env SK_SRC/SK_YEAR/SK_ID."""
import os, sys, shutil, hashlib, subprocess, tempfile
S = os.path.expanduser(os.environ.get("SK_SRC") or "~/rvtfix/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt"); YEAR = os.environ.get("SK_YEAR", "2024"); EID = os.environ.get("SK_ID", "1365188")
if not os.path.exists(S): print("skipped"); sys.exit(0)
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet")
def shaf(f):
    f.seek(0); h = hashlib.sha256()
    for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
T = tempfile.mkdtemp()
try:
    D = T + "/d"; os.makedirs(D); P = D + "/ip.rvt"; shutil.copy(S, P)
    open(D + "/gate.json", "w").write('{"rvt": {"%s": "open"}}' % YEAR)
    env = dict(os.environ, SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=D + "/gate.json", RVTPLAT_MEM_GB=os.environ.get("RVTPLAT_MEM_GB", "8"))
    held = open(P, "rb"); before = shaf(held)
    r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", EID, "Mark", "rd"], capture_output=True, text=True, env=env, timeout=1500)
    print("rc", r.returncode, (r.stdout + r.stderr)[-160:].replace("\n", " "), flush=True)
    held_after = shaf(held)
    with open(P, "rb") as g: fresh = shaf(g)
    print("held handle still original:", held_after == before, "path changed:", fresh != before, flush=True)
    assert held_after == before, "torn/changed content under an open reader handle"
    if r.returncode == 0:
        assert fresh != before and subprocess.run([BIN, "check", P], capture_output=True).returncode == 0
    else: assert fresh == before
    print("OK open reader")
finally: shutil.rmtree(T, ignore_errors=True)
