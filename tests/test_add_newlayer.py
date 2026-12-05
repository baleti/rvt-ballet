"""tools/rvt_add_newlayer.py (LAB, c2x-opusadds 2026-12-04): element ADD in Revit's incremental-save layout (one new partition with the new
records + superseding copies, rows re-pointed to the new episode). Fast: refusals write nothing. Slow (RVT_SLOW=1, local twin outputs): the
tool reproduces the q119 build that the Revit VM read back identical to Revit's own in-place save of the same viewport add (Facades 2025);
only the per-save GUID/time streams may differ."""
import os, sys, subprocess, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, 'tools', 'rvt_add_newlayer.py')
FA25 = os.path.expanduser('~/rvt-research/corpus/2025/52_Snowdon_Towers_Sample_Facades.rvt')
X119 = os.path.expanduser('~/c2x-diff/c2xq119/after.rvt'); Q119 = os.path.expanduser('~/c2x-opusadds-work/q119/q119a.rvt')
STUB = os.path.expanduser('~/c5x-opus/abl74/seed25.rvt')
RA23 = os.path.expanduser('~/rvt-research/corpus/2023/37_rst_advanced_sample_project.rvt'); RB23 = os.path.expanduser('~/rvt-research/corpus/2023/36_rst_basic_sample_project.rvt')

def run(*a):
    return subprocess.run([sys.executable, TOOL] + list(a), capture_output=True, text=True, env=dict(os.environ, RVT_CORE_NOCACHE='1'))

class T(unittest.TestCase):
    @unittest.skipUnless(os.path.exists(FA25) and os.path.exists(STUB), 'Autodesk Facades 2025 sample / stub not present')
    def test_refuses_without_new_partition(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = run(FA25, STUB, STUB + '.absent', out)      # X = an unrelated 2025 file: its partitions are not BASE's plus one
            self.assertEqual(r.returncode, 2, r.stderr); self.assertIn('not BASE plus one new partition', r.stderr); self.assertFalse(os.path.exists(out))

    @unittest.skipUnless(os.environ.get('RVT_SLOW') and all(map(os.path.exists, (FA25, X119, Q119, STUB))), 'slow (~5 min) and needs the local q119 twin + build')
    def test_reproduces_vm_pass_build(self):
        sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); import cfb
        with tempfile.TemporaryDirectory(dir=os.path.dirname(Q119)) as d:
            out = os.path.join(d, 'nl.rvt'); r = run(FA25, X119, '-', out)      # generated stub (q121): same bytes as the donor-stub build
            self.assertEqual(r.returncode, 0, r.stderr[-500:])
            a = cfb.CFB(open(out, 'rb').read()).streams(); b = cfb.CFB(open(Q119, 'rb').read()).streams()
            self.assertEqual(sorted(a), sorted(b))
            diff = sorted(n for n in a if bytes(a[n].data) != bytes(b[n].data))
            self.assertEqual(diff, ['BasicFileInfo', 'Global/DocumentIncrementTable', 'Global/History'])

    @unittest.skipUnless(os.path.exists(FA25), 'Autodesk Facades 2025 sample not present')
    def test_stub_stream_layout(self):
        """generated stub = Revit's empty partition after inflate: 3 terminator members, version word from the base, f6 101/102/103"""
        sys.path[:0] = [os.path.join(ROOT, 'tools'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
        import struct, cfb, rvtw, wlpart, rvt_add_newlayer as N
        S = cfb.CFB(open(FA25, 'rb').read()).streams(); s = N.stub_stream(bytes(S['Partitions/14'].data))
        p = wlpart.Partition(rvtw.Stream(s), hs=20)
        self.assertEqual([bytes(m['raw']) for m in p.mem], [b'\xff' * 8 + b'\0' * 8] + [b'\xff' * 8 + b'\x01' + b'\0' * 11] * 2)
        self.assertEqual(struct.unpack_from('<I', bytes(p.hdr), 8)[0], 0x391)
        self.assertEqual([struct.unpack_from('<I', g, 24)[0] for g in p.gaps], [0x66, 0x67])

    @unittest.skipUnless(os.path.exists(RA23) and os.path.exists(RB23), 'Autodesk 2023 rst samples not present')
    def test_stub_stream_2023_stamps(self):
        """c3x-opusdiag 12-05: a W=4 (2023) stub takes the frame stamp words from the base partition (Revit 2023 4e/47/61, not the 2024+
        d9/d2/ee): equal to Revit's own empty 2023 partition (36 rst_basic /57) in members, header, frames and section end; only the deflate
        bytes of the 3 tiny members differ (the build re-deflates every member)"""
        sys.path[:0] = [os.path.join(ROOT, 'tools'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
        import struct, cfb, rvtw, wlpart, rvt_add_newlayer as N
        def words(x):
            q = rvtw.Stream(x).payload; l0 = struct.unpack_from('<I', q, 28)[0] - 8; k = q.rfind(q[18:20] + b'\0' * 16)
            return q[:20], q[18:20], q[44 + l0:46 + l0], q[k + 18:k + 20]
        gen = N.stub_stream(bytes(cfb.CFB(open(RA23, 'rb').read()).streams()['Partitions/9'].data), W=4)
        don = bytes(cfb.CFB(open(RB23, 'rb').read()).streams()['Partitions/57'].data)
        self.assertEqual(words(gen), words(don))
        self.assertEqual([bytes(m['raw']) for m in wlpart.Partition(rvtw.Stream(gen), hs=20).mem], [bytes(m['raw']) for m in wlpart.Partition(rvtw.Stream(don), hs=20).mem])
        self.assertEqual(len(gen), len(don))

if __name__ == '__main__': unittest.main()
