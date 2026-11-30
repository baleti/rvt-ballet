"""Container regression (c5x-opusupgrade item 75): the lab/ADD CFB writer (write-lab cfb.write) must re-place a stream that crosses
the mini-stream cutoff (grows past 4096 B or shrinks under it) and must write a correct DIFAT when the FAT needs more than 109
sectors. Judged by an independent parser (olefile, strict defects) plus our own reader, byte-exact for every stream. The DIFAT case is
simulated with 512-byte sectors (v3) so it needs ~30 MB instead of a >457 MB file. Autodesk sample only."""
import os, struct, sys, tempfile, unittest
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
SRC = os.path.expanduser('~/rvt-research/corpus/2024/42_Snowdon_Towers_Sample_HVAC.rvt')
try:
    import olefile
except ImportError:
    olefile = None


def _check(path, exp):
    import cfb
    o = olefile.OleFileIO(path, raise_defects=olefile.DEFECT_INCORRECT)
    bad = [n for n in exp if o.openstream(n).read() != exp[n]]
    o.close()
    s = cfb.CFB(open(path, 'rb').read()).streams()
    return bad + ['cfb:' + n for n in exp if bytes(s[n].data) != exp[n]]


@unittest.skipUnless(olefile and os.path.exists(SRC), 'needs olefile and the Autodesk Snowdon HVAC 2024 sample')
class CfbWriteContainer(unittest.TestCase):
    def setUp(self):
        self.buf = open(SRC, 'rb').read()

    def _load(self):
        import cfb
        c = cfb.CFB(self.buf); S = c.streams()
        return c, S, {k: bytes(S[k].data) for k in S}

    def test_mini_cutoff_crossing(self):
        import cfb
        for case in ('grow', 'shrink', 'both'):
            c, S, exp = self._load()
            small = max((len(v), k) for k, v in exp.items() if 0 < len(v) < c.cutoff)[1]
            big = min((len(v), k) for k, v in exp.items() if len(v) >= c.cutoff)[1]
            if case in ('grow', 'both'):
                S[small].data = exp[small] + b'\xab' * (c.cutoff + 100 - len(exp[small])); exp[small] = bytes(S[small].data)
            if case in ('shrink', 'both'):
                S[big].data = exp[big][:c.cutoff - 1]; exp[big] = bytes(S[big].data)
            with tempfile.TemporaryDirectory() as d:
                out = os.path.join(d, 'o.rvt'); cfb.write(c, out)
                self.assertEqual(_check(out, exp), [], case)

    def test_difat_over_109_fat_sectors(self):
        import cfb
        c, S, exp = self._load()
        h = bytearray(c.header); struct.pack_into('<H', h, 26, 3); struct.pack_into('<H', h, 30, 9)
        c.header = bytes(h); c.ss = 512; c.major = 3
        k = sorted(n for n in S if n.startswith('Partitions/'))[0]
        S[k].data = exp[k] + bytes(range(256)) * (7_000_000 // 256); exp[k] = bytes(S[k].data)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt'); cfb.write(c, out)
            hd = open(out, 'rb').read(76)
            self.assertGreater(struct.unpack_from('<I', hd, 44)[0], 109)      # FAT sectors: the DIFAT path is exercised
            self.assertGreater(struct.unpack_from('<I', hd, 72)[0], 0)        # DIFAT sectors written
            self.assertEqual(_check(out, exp), [])


if __name__ == '__main__':
    unittest.main()
