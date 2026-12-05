"""Packaging tests for rvtreader: library API, CLI exit codes, batch mode. Synthetic data only plus the first Autodesk sample if present."""
import glob, json, os, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
import rvtreader


def tmpfile(data, suffix='.rvt'):
    fd, p = tempfile.mkstemp(suffix=suffix); os.write(fd, data); os.close(fd); return p


class T(unittest.TestCase):
    def test_recoll_fills_catalog(self):
        from rvtreader import catalog
        p = tmpfile(b'not a revit file' * 20, '.rvt'); db = tmpfile(b'', '.db')
        try:
            env = dict(os.environ, RVT2RECOLL_CATALOG=db)
            r = subprocess.run([sys.executable, '-m', 'rvtreader.recoll', p], cwd=ROOT, env=env, capture_output=True)
            self.assertIn(r.returncode, (2, 3, 4))
            self.assertEqual(catalog.add(db, [p]), 0)   # already recorded by the filter
        finally: os.remove(p); os.remove(db)

    def test_garbage_is_corrupt(self):
        p = tmpfile(b'not revit' * 20)
        try:
            res, code = rvtreader.extract(p); self.assertEqual(code, 4); self.assertEqual(res['schema_version'], 1); self.assertEqual(res['status'], 'error')
        finally: os.remove(p)

    def test_missing(self):
        self.assertEqual(rvtreader.extract('/nonexistent/x.rvt')[1], 4)

    def test_batch_cli(self):
        p = tmpfile(b'junk'); lst = tmpfile(('%s\n%s\n' % (p, p)).encode(), '.txt')
        try:
            r = subprocess.run([sys.executable, '-m', 'rvtreader.cli_main', '--batch', lst, '--timeout', '30'], capture_output=True, text=True, cwd=ROOT)
            self.assertEqual(len(r.stdout.strip().splitlines()), 2); self.assertEqual(r.returncode, 4)
        finally: os.remove(p); os.remove(lst)

    def test_memcap_error_not_crash(self):
        p = tmpfile(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1' + b'\0' * 600)
        try:
            res, code = rvtreader.extract_isolated(p, timeout=30, mem_mb=1)
            self.assertEqual(code, 4); self.assertEqual(res['status'], 'error')
        finally: os.remove(p)

    def test_catalog_parse_counts(self):
        from rvtreader import catalog
        ent, cats = catalog.parse_counts(['Entities: 9 levels, 16 grids, 8 sheets', 'Elements by category: cat -1 5398, Lines 3956, <Sketch> 383, Text Notes 229'])
        self.assertEqual(ent['levels'], 9); self.assertEqual(cats['Lines'], 3956); self.assertEqual(cats['<Sketch>'], 383); self.assertEqual(len(cats), 4)

    def test_cache_roundtrip(self):
        from rvtreader.cache import Cache
        d = tempfile.mkdtemp(); p = tmpfile(b'x' * 100)
        try:
            c = Cache(d, 5); self.assertIsNone(c.get(p)); c.put(p, {'a': 1}, 3); self.assertEqual(c.get(p), ({'a': 1}, 3))
        finally:
            os.remove(p)
            for n in os.listdir(d): os.remove(os.path.join(d, n))
            os.rmdir(d)

    def test_sql_adapter(self):
        from rvtreader import sqlq
        import sqlite3
        p = tmpfile(b'junk')
        try:
            cols, rows = sqlq.query('select status from files', [p]); self.assertEqual(rows, [('error',)])
            with self.assertRaises(sqlite3.Error): sqlq.query('drop table files', [p])
        finally: os.remove(p)

    def test_rows_units_to_mm(self):
        from rvtreader import rows
        r = rows.table_rows(dict(file='/x/a.rvt', version=2022, entity_rows=dict(levels=[dict(id=1, name='L', elevation_ft=10.0)]), category_counts={'Walls': 3}))
        lv = [x for x in r if x['row'] == 'level'][0]
        self.assertAlmostEqual(lv['elevation'], 3048.0); self.assertEqual(lv['elevation-ft'], 10.0)
        self.assertEqual([x for x in r if x['row'] == 'category'][0]['count'], 3)

    def test_element_rows_normalise_and_convert(self):
        from rvtreader import rows
        import rvt_params
        orig = rvt_params.params
        rvt_params.STORED = {7: {'Mark', 'Comments'}}
        rvt_params.params = lambda path: {7: dict(**{'class': 'SWall', 'params': {'Unconnected Height': 10.0, 'Mark': 'W1', 'Unconnected Height|Double': 9.0, 'Category|ElementId': -2000011, 'Top Offset': -1.0, 'Comments': ''}})}
        try: r = rows.element_rows('/x/a.rvt', dict(file='a.rvt', version='2022'))[0]
        finally: rvt_params.params = orig
        self.assertEqual(r['category'], 'Walls'); self.assertAlmostEqual(r['unconnected-height'], 3048.0); self.assertAlmostEqual(r['top-offset'], -304.8)
        self.assertEqual(sorted(r['reproduced']), ['top-offset', 'unconnected-height'])   # not in the stored set
        self.assertEqual(r['mark'], 'W1'); self.assertNotIn('unconnected-height|double', r)

    def test_catalog_prune(self):
        from rvtreader import catalog, prune, rows
        try: rows.docq_bin()
        except FileNotFoundError: self.skipTest('docq not built')
        a = tmpfile(b'x' * 10); b = tmpfile(b'y' * 12); db = tmpfile(b'', '.db')
        try:
            con = catalog.connect(db)
            for p, cats in ((a, {'Walls': 5}), (b, {'Doors': 2})):
                st = os.stat(p)
                con.execute('insert into files(path,size,mtime,version,categories) values(?,?,?,?,?)', (p, st.st_size, st.st_mtime, '2022', json.dumps(cats)))
            con.commit(); con.close()
            self.assertEqual(prune.candidates('//category wall', [a, b], db), ([a], 1))
            self.assertEqual(prune.candidates('//version 2024', [a, b], db), ([], 2))
            self.assertEqual(prune.candidates('!//category wall', [a, b], db), ([a, b], 0))
        finally:
            for p in (a, b, db): os.remove(p)

    def test_sql_virtual_tables_pushdown(self):
        try: import apsw  # noqa
        except ImportError: self.skipTest('apsw not installed')
        from rvtreader import sqlvt
        a = tmpfile(b'not a revit file ' * 10); b = tmpfile(b'neither is this one ' * 10)
        cols, rows = sqlvt.query('select file from files', [a, b])
        self.assertEqual(len(rows), 2)
        cols, rows = sqlvt.query("select file from files where file = '%s'" % os.path.basename(b), [a, b])
        self.assertEqual([r[0] for r in rows], [b])

    def test_usage(self):
        self.assertEqual(subprocess.run([sys.executable, '-m', 'rvtreader.cli_main'], capture_output=True, cwd=ROOT).returncode, 1)

    @unittest.skipUnless(glob.glob(os.path.join(ROOT, 'corpus', '2020', '*.rvt')), 'no Autodesk sample')
    def test_sample(self):
        f = sorted(glob.glob(os.path.join(ROOT, 'corpus', '2020', '*.rvt')))[0]
        res, code = rvtreader.extract_isolated(f, timeout=300, mem_mb=8192)
        self.assertIn(code, (0, 3)); self.assertTrue(res['lines'][0].startswith('# Revit file')); self.assertTrue(res['version']); self.assertFalse(res['errors'], res['errors']); self.assertTrue(any(l.startswith('Entities:') for l in res['lines']))


if __name__ == '__main__': unittest.main()
