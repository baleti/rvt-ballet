"""c6x-rvtread queue 74: ecc.check_many must give the same verdicts as ecc.check (synthetic pages, random bit flips)."""
import os, sys, random
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab')]
import ecc
def test_same_verdicts():
    random.seed(7)
    for N in (4096, 6679, 65249):
        good = [ecc.parity(os.urandom(ecc.data_capacity(N)), N) for _ in range(6)]
        bad = []
        for p in good[:3]:
            x = bytearray(p); x[random.randrange(N)] ^= 1 << random.randrange(8); bad.append(bytes(x))
        pages = good + bad
        assert ecc.check_many(pages) == [ecc.check(p) for p in pages]
        assert ecc.check_many(good) == [True] * 6 and not any(ecc.check_many(bad))
