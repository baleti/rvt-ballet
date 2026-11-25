"""c6x-opusfams 2026-11-25 (OPUS-FAMS 26/28): frame size invariants the load-.rfa block transplant (tools/famload/famload_blocks.py) patches.
In an element partition, the frame between gzip members j and j+1 is 32 bytes (member frame: @2 = comp(j)+8, @16 = comp(j+1)+8) or
220 bytes (block frame: @2 = comp(j)+8, @204 = comp(j+1)+8). Checked on every Autodesk 2024/2025/2026 HVAC corpus sample present; skipped otherwise."""
import os, sys, glob, struct
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research/write-lab', '~/rvt-research')] + [os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'famload')]
def test_frames():
    fs = [f for y in (2024, 2025, 2026) for f in glob.glob(os.path.expanduser('~/rvt-research/corpus/%d/*HVAC.rvt' % y))]
    if not fs: print('skip'); return
    from famload_blocks import load
    for f in fs:
        _, _, _, P, M = load(f); n32 = n220 = 0
        for j in range(len(M) - 1):
            fr = P[M[j][1]:M[j + 1][0]]; own = M[j][1] - M[j][0] + 8; nxt = M[j + 1][1] - M[j + 1][0] + 8
            assert len(fr) in (32, 220), (f, j, len(fr))
            assert struct.unpack_from('<I', fr, 2)[0] == own, (f, j, 'own')
            assert struct.unpack_from('<I', fr, 16 if len(fr) == 32 else 204)[0] == nxt, (f, j, len(fr), 'next')
            n32 += len(fr) == 32; n220 += len(fr) == 220
        assert n220 > 0, (f, 'no block frames')
        print(os.path.basename(f), 'frames ok', n32, n220)
if __name__ == '__main__': test_frames(); print('OK')
