"""c4x-opusyears 2026-11-23: safety item "writer never overwrites its input" on a pre-2024 Autodesk sample (year from SO_YEAR, default 2022, Construction template; local corpus only).
Product SAVE AS with a pending Comments edit to the source path, a hard link, a symlink and a /./ alias must be refused (BadDest) with the source byte-identical and nothing new in its directory.
Measured 2020-2023: 16/16 refused."""
import os, sys, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))

def test_save_as_self_pre2024():
    y = os.environ.get("SO_YEAR", "2022"); pat = "*rst_basic*" if y == "2020" else "*Construction-DefaultMetric.rte"
    r = subprocess.run([sys.executable, os.path.join(HERE, "_selfover_pre2024.py"), y, pat], capture_output=True, text=True, timeout=1800)
    assert "RESULT 4 / 4" in r.stdout, r.stdout[-2000:] + r.stderr[-2000:]
