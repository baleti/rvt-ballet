"""rvt_level_latest_patch.patch_v3 (general E0/D/E2/E3 registry chain, variable entries, name counter skips existing names) reproduces
Revit's OWN Level.Create Global/Latest byte for byte on three same-session Revit witnesses of Autodesk samples: rme_basic 2023 (counter
'Level 2' -> 'Level 4' because 'Level 3' exists), rst_basic 2023, rst_basic 2021 (c4x-opusadds 2026-11-23). Witness files are local
(~/c1x-opusadds-work/wit*), skipped when absent."""
import os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(HERE, '..', 'tools'), os.path.expanduser('~/rvt-research/write-lab'), os.path.join(HERE, '..')]
W = os.path.expanduser(os.environ.get('WITROOT', '~/c1x-opusadds-work'))
CASES = (('wit23rme', 892383), ('wit23', 1480130), ('wit21', 1474326))
def _lat(f):
    import cfb, rvtw
    Q = rvtw.Stream(bytes(cfb.CFB(open(f, 'rb').read()).streams()['Global/Latest'].data)).payload; return rvtw.read_member(Q, Q.find(rvtw.GZ))[0]
class V3(unittest.TestCase):
    def test_witnesses_byte_equal(self):
        import rvt_level_latest_patch as P, rvtballet.fastquery as FQ
        done = 0
        for d, nid in CASES:
            a, r = os.path.join(W, d, 'A.rvt'), os.path.join(W, d, 'lvl.rvt')
            if not (os.path.exists(a) and os.path.exists(r)): continue
            q = FQ.levels_grids(a); lv = sorted(x['id'] for x in q['levels']); names = [x['name'] for x in q['levels']]
            P.set_width(4)
            try: self.assertEqual(P.patch_v3(_lat(a), lv, nid, names=names)[0], _lat(r), d)
            finally: P.set_width(8)
            done += 1
        if not done: self.skipTest('no witness pairs on disk')
    def test_counter_skips_existing(self):
        import rvt_level_latest_patch as P, struct
        raw = b'\0' * 8 + struct.pack('<I', 7) + 'Level 2'.encode('utf-16-le') + b'\x00\x7a\xe1\xff' + b'\0' * 8
        P.set_width(4)
        try: pos, dl, ins = P.bump_counter(raw, [], ['Level 1', 'Level 2', 'Level 3'])
        finally: P.set_width(8)
        self.assertEqual(ins[4:].decode('utf-16-le'), 'Level 4')
if __name__ == '__main__': unittest.main()
