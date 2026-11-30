"""c1x-rvtmatrix 172c: 4096-char non-ASCII Mark set in place on the Autodesk Snowdon HVAC sample (YEARS env, default 2024).
Save must be accepted as verified (0 unexpected differences) with a backup, and the file must pass `check`. Revit VM judge (2024/25/26) was 3/3 PASS. Offline."""
import os, shutil, subprocess, tempfile, glob
CORP = {"2024": "~/rvt-research/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt", "2025": "~/rvt-research/corpus/2025/48_Snowdon_Towers_Sample_HVAC.rvt", "2026": "~/rvt-research/corpus/2026/54_Snowdon_Towers_Sample_HVAC.rvt"}
BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bin", "rvt-ballet"); EID = "1365188"
V = ("Aé中" * 1400)[:4096]
for y in os.environ.get("YEARS", "2024").split(","):
    S = os.path.expanduser(CORP[y])
    if not os.path.exists(S): print(y, "skipped"); continue
    T = tempfile.mkdtemp()
    try:
        D = T + "/d"; os.makedirs(D); P = D + "/ip.rvt"; shutil.copy(S, P)
        open(D + "/gate.json", "w").write('{"rvt": {"%s": "open"}}' % y)
        env = dict(os.environ, SAVEGATE_JOURNAL=T + "/j", SAVEGATE_CACHE=T + "/c", RVTBALLET_ALLOW_OVERWRITE="1", SAVEGATE_GATE=D + "/gate.json", RVTPLAT_MEM_GB=os.environ.get("RVTPLAT_MEM_GB", "8"))
        r = subprocess.run([BIN, "edit", P, "--in-place", "--set-string", EID, "Mark", V], capture_output=True, text=True, env=env, timeout=2400)
        out = r.stdout + r.stderr
        assert r.returncode == 0, y + ": " + out[-300:]
        assert "verified: 0 unexpected differences" in out, out[-300:]
        assert glob.glob(D + "/.savegate/ip.rvt.*"), "no backup"
        assert subprocess.run([BIN, "check", P], capture_output=True, env=env).returncode == 0
        print(y, "OK")
    finally: shutil.rmtree(T, ignore_errors=True)
print("OK long mark")
