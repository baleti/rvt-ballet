"""tools/rvt_add_replay4.py (c2x-opusadds 2026-11-26): 4-byte (Revit 2020-2023) ADD by anchored replay of a Revit witness pair (A = SaveAs of the
vendor file, X = SaveAs after one API add). Checks: replayed onto A it reproduces Revit's Global/Latest and every new record exactly (view: 11
records incl. Level/DBViewPlan/SketchGrid; floor: 8 incl. Floor/VarSketch/CurveElem); on the vendor file its sheet Latest equals the
independent rule of rvt_add_sheet_gen4.py; a witness pair whose ids do not line up refuses cleanly with no output and the base untouched.
Local-only Autodesk samples and witnesses; skipped when absent."""
import hashlib, os, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); TOOLS = os.path.join(HERE, '..', 'tools')
sys.path[:0] = [TOOLS, os.path.join(HERE, '..'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
os.environ['RVT_GEOM'] = '1'
WIT = os.path.expanduser(os.environ.get('SHEET4_WIT', '~/c2x-opusadds-work/wit'))
C = os.path.expanduser('~/rvt-research/corpus')
V23 = '%s/2023/36_rst_basic_sample_project.rvt' % C
h = lambda f: hashlib.sha256(open(f, 'rb').read()).hexdigest()
def run(tool, *a): return subprocess.run([sys.executable, os.path.join(TOOLS, tool)] + [str(x) for x in a], capture_output=True, text=True, timeout=3600)
class T(unittest.TestCase):
    def _eq(self, y, kind, first, n):
        A, X = '%s/w%d/A.rvt' % (WIT, y), '%s/w%d/%s.rvt' % (WIT, y, kind)
        if not (os.path.exists(A) and os.path.exists(X)): self.skipTest('no Revit %d %s witness' % (y, kind))
        import adiff, rvtgen
        h0 = h(A)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt'); r = run('rvt_add_replay4.py', A, A, X, first, n, out)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(adiff.graw(out, 'Global/Latest'), adiff.graw(X, 'Global/Latest'))
            go, gx = rvtgen.Gen(out), rvtgen.Gen(X)
            for t in range(first, first + n):
                a, b = go.template(t), gx.template(t)
                for k in ('hdr', 'item', 'row'): self.assertEqual(bytes(a[k]), bytes(b[k]), (t, k))
                self.assertEqual(bytes(a['rec'])[4:], bytes(b['rec'])[4:], t)
        self.assertEqual(h(A), h0)
    def test_view_2023(self): self._eq(2023, 'view', 1480130, 11)
    def test_floor_2023(self): self._eq(2023, 'floor', 1480130, 8)
    def test_view_2020(self): self._eq(2020, 'view', 1474096, 11)
    def test_floor_2023_carries_existing(self):
        """RVT_REPLAY4_EXIST=1: Revit's floor add also rewrites column 1175187 (new floor in its ElementParents.m_deletion); carried exactly"""
        A, X = '%s/w2023/A.rvt' % WIT, '%s/w2023/floor.rvt' % WIT
        if not (os.path.exists(A) and os.path.exists(X)): self.skipTest('no Revit 2023 floor witness')
        import rvtgen
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            r = subprocess.run([sys.executable, os.path.join(TOOLS, 'rvt_add_replay4.py'), A, A, X, '1480130', '8', out], capture_output=True, text=True, timeout=3600, env=dict(os.environ, RVT_REPLAY4_EXIST='1'))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertIn('1175187', r.stdout)
            a, b = rvtgen.Gen(out).template(1175187), rvtgen.Gen(X).template(1175187)
            self.assertEqual(bytes(a['hdr']), bytes(b['hdr'])); self.assertEqual(bytes(a['rec'])[4:], bytes(b['rec'])[4:])
    def test_carried_record_keeps_this_files_predecessor_link(self):
        """RVT_REPLAY4_EXIST on the vendor Arch_Link_Model 2023 roof: Revit's witness rewrites Room 223201 + LevelRoomPlan 222955. Bytes 0..4 of a
        record are the PREDECESSOR's length; the witness copy carried the witness file's predecessor (A=338 / 82558) and Revit SILENTLY DROPPED
        the vendor predecessors 222953/223200 (+ their room tags) (VM ar23x, 2026-11-27). rvtgen.replace_existing must keep this file's link."""
        D = os.path.expanduser('~/c2x-opusadds-work/wit6/w2023'); V = '%s/2023/38_Arch_Link_Model.rvt' % C
        A, X = '%s/A.rvt' % D, '%s/roof.rvt' % D
        if not all(map(os.path.exists, (A, X, V))): self.skipTest('no 2023 Arch sample / roof witness')
        import struct, rvtgen
        h0 = h(V)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt')
            env = dict(os.environ, RVT_REPLAY4_EXIST='1', RVT_REPLAY4_CF='1', RVT_REPLAY4_GAP='1', RVT_CORE_NOCACHE='1')
            r = subprocess.run([sys.executable, os.path.join(TOOLS, 'rvt_add_replay4.py'), V, A, X, '422427', '17', out], capture_output=True, text=True, timeout=3600, env=env)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertIn('223201', r.stdout)
            tr, wh = rvtgen.row_partitions(out); g = rvtgen.Gen(out, part=wh[223201])
            for prev, cur in ((222953, 222955), (223200, 223201)):
                p, c = bytes(g.template(prev)['rec']), bytes(g.template(cur)['rec'])
                self.assertEqual(struct.unpack_from('<I', c, 0)[0], struct.unpack_from('<I', p, 12)[0], (prev, cur))
        self.assertEqual(h(V), h0)
    def test_sheet_vendor_matches_rule(self):
        A, X = '%s/w2023/A.rvt' % WIT, '%s/w2023/sheet.rvt' % WIT
        if not all(map(os.path.exists, (A, X, V23))): self.skipTest('no 2023 sample / witness')
        import adiff
        h0 = h(V23)
        with tempfile.TemporaryDirectory() as d:
            o1, o2 = os.path.join(d, 'r.rvt'), os.path.join(d, 's.rvt')
            r1 = run('rvt_add_replay4.py', V23, A, X, 1480130, 5, o1); r2 = run('rvt_add_sheet_gen4.py', V23, X, 1480130, o2)
            self.assertEqual(r1.returncode, 0, r1.stderr); self.assertEqual(r2.returncode, 0, r2.stderr)
            self.assertEqual(adiff.graw(o1, 'Global/Latest'), adiff.graw(o2, 'Global/Latest'))
        self.assertEqual(h(V23), h0)
    def test_chained_add_headers_after_previous_add(self):
        """second ADD on an ADD output (sheet, 5 new elements at the header front, then fill pattern) with HDR_SKIP=REC_SKIP=5: the new header
        must come AFTER the 5 (Revit's order, VM 379/381). write-lab rvtgen used HDR_SKIP only to switch off its front-new refusal and still
        inserted at offset 0 (the silent-mispair layout of VM 374/384) until c2x-opusadds 2026-11-27."""
        A, S, F = '%s/w2023/A.rvt' % WIT, '%s/w2023/sheet.rvt' % WIT, os.path.expanduser('~/c2x-opusadds-work/wit2/w2023/fillpat.rvt')
        if not all(map(os.path.exists, (V23, A, S, F))): self.skipTest('local witnesses absent')
        import rvtgen, frontnew
        with tempfile.TemporaryDirectory() as d:
            s1, s2 = os.path.join(d, 's.rvt'), os.path.join(d, 'sf.rvt')
            env = dict(os.environ, RVT_CORE_NOCACHE='1', RVT_REPLAY4_GAP='1')
            r = subprocess.run([sys.executable, os.path.join(TOOLS, 'rvt_add_replay4.py'), V23, A, S, '1480130', '5', s1], capture_output=True, text=True, timeout=3600, env=env)
            self.assertTrue(os.path.exists(s1), r.stdout[-300:] + r.stderr[-300:])
            env.update(HDR_SKIP='5', REC_SKIP='5')
            r = subprocess.run([sys.executable, os.path.join(TOOLS, 'rvt_add_replay4.py'), s1, os.path.expanduser('~/c2x-opusadds-work/wit2/w2023/A.rvt'), F, '1480130', '1', s2], capture_output=True, text=True, timeout=3600, env=env)
            self.assertTrue(os.path.exists(s2), r.stdout[-300:] + r.stderr[-300:])
            tr, wh = rvtgen.row_partitions(s2); g = rvtgen.Gen(s2, part=sorted(set(wh.values()))[-1])
            ids = frontnew.header_ids(g.bj, g.W, 7)
            sheet = frontnew.header_ids(rvtgen.Gen(s1, part=sorted(set(wh.values()))[-1]).bj, g.W, 5)
            self.assertEqual(ids[:5], sheet); self.assertGreater(ids[5], max(sheet))      # the 5 sheet headers first, then the new one
    def test_misaligned_pair_refuses_clean(self):
        A, X = '%s/w2023/A.rvt' % WIT, '%s/w2023/sheet.rvt' % WIT
        if not all(map(os.path.exists, (A, X, V23))): self.skipTest('no 2023 sample / witness')
        h0 = h(V23)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'o.rvt'); r = run('rvt_add_replay4.py', V23, A, X, 1480131, 5, out)
            self.assertNotEqual(r.returncode, 0); self.assertIn('REFUSED', r.stdout + r.stderr); self.assertNotIn('Traceback', r.stderr)
            self.assertEqual(os.listdir(d), [])
        self.assertEqual(h(V23), h0)
if __name__ == '__main__': unittest.main()
