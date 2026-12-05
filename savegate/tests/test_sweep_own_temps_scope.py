"""sweep_own_temps removes only temps of THIS target: not another document in the same folder, not one whose name extends this one (a.bin vs a.bin.bak, a.bin2). Synthetic."""
import os
from savegate import atomic

def _mk(d, dest):
    p = atomic._temp_prefix(dest); n = os.path.join(d, p + "abc123xy.sgtmp"); open(n, "wb").write(b"t"); return n

def test_scope(tmp_path):
    d = str(tmp_path); a = os.path.join(d, "a.bin"); open(a, "wb").write(b"x")
    mine = _mk(d, a); others = [_mk(d, os.path.join(d, n)) for n in ("b.bin", "a.bin.bak", "a.bin2", "A.bin")]
    k = atomic.sweep_own_temps(a)
    assert k == 1 and not os.path.exists(mine)
    assert all(os.path.exists(o) for o in others if o != mine), [os.path.basename(o) for o in others if not os.path.exists(o)]
    assert os.path.exists(a)
