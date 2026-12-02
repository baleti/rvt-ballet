import time, unittest
from rvtx import safepath


class RegexProbe(unittest.TestCase):
    def test_catastrophic_pattern_rejected_fast(self):
        t = time.time()
        for p in ('(.*)*x', '(a+)+$'): self.assertFalse(safepath.regex_probe_ok(p, seconds=2), p)
        self.assertLess(time.time() - t, 8)

    def test_normal_patterns_pass(self):
        for p in ('^M_', 'Pile Cap|Beam', '^000_BreakLine_Pick', 'Help Button', r'^[A-Z]\w+ - \d+$'):
            self.assertTrue(safepath.regex_probe_ok(p), p)


if __name__ == '__main__': unittest.main()
