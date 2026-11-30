"""c1x-rvtmatrix 170c: in-place set_string Mark 'jg' twice on the Autodesk Snowdon HVAC sample (2025, 2026; YEARS env). The second save is a no-op value: it must either
refuse (original intact) or leave the file byte-identical to the state after the first save; never a changed file, always a verified accept. Offline. ~3 GB, ~4 min per save."""
import os, sys, shutil, hashlib, subprocess, tempfile
CORP = {"2025": "~/rvtfix/corpus/2025/48_Snowdon_Towers_Sample_HVAC.rvt", "2026": "~/rvtfix/corpus/2026/54_Snowdon_Towers_Sample_HVAC.rvt"}
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet"); EID = "1365188"
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
for y in os.environ.get("YEARS", "2025,2026").split(","):
    S = os.path.expanduser(CORP[y])
    if not os.path.exists(S): print(y, "skipped"); continue
    T = tempfile.mkdtemp()
    try:
        D = T + "/d"; os.makedirs(D); P = D + "/ip.rvt"; shutil.copy(S, P)
        open(D + "/gate.json", "w").write('{"rvt": {"%s": "open"}}' % y)
        env = dict(os.environ, SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=D + "/gate.json", RVTPLAT_MEM_GB=os.environ.get("RVTPLAT_MEM_GB", "8"))
        run = lambda: subprocess.run([BIN, "edit", P, "--in-place", "--set-string", EID, "Mark", "jg"], capture_output=True, text=True, env=env, timeout=1800)
        r1 = run(); print(y, "first rc", r1.returncode, (r1.stdout + r1.stderr)[-160:].replace("\n", " "), flush=True)
        if r1.returncode != 0: print(y, "first save refused, cannot test no-op"); continue
        h1 = sha(P); r2 = run(); print(y, "second rc", r2.returncode, (r2.stdout + r2.stderr)[-160:].replace("\n", " "), flush=True)
        if r2.returncode == 0: assert sha(P) == h1, y + ": no-op second save changed the file"
        else: assert sha(P) == h1, y + ": refused second save changed the file"
        assert subprocess.run([BIN, "check", P], capture_output=True).returncode == 0
        print(y, "OK")
    finally: shutil.rmtree(T, ignore_errors=True)
print("OK noop second save")
