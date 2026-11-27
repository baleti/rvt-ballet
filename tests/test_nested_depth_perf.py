import time, unittest
from rvtx import rfa


class Chain(rfa.Builder):
    """nested_docs returns ALL descendants (flattened), like the real Builder.nested_docs"""
    def __init__(self, n): self.n = n
    def nested_docs(self, k, seen=None): return [(c, 'g') for c in range(k + 1, self.n)]


class DepthPerf(unittest.TestCase):
    def test_long_chain_is_not_exponential(self):
        t = time.time()
        self.assertEqual(Chain(60).nested_depth(0), 59)      # the unmemoised recursion needed ~2**59 steps
        self.assertLess(time.time() - t, 5)

    def test_cycle_inside_chain(self):
        class C(Chain):
            def nested_docs(self, k, seen=None): return [(c, 'g') for c in range(self.n) if c != k]      # everything nests everything
        self.assertEqual(C(8).nested_depth(0), 7)
