import glob, os, shutil, subprocess, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = sorted(glob.glob(os.path.join(ROOT, 'out', 'all', '2024', 'families', '*', '*.rfa')))[:3]


@unittest.skipUnless(len(SRC) == 3, 'needs out/all/2024 public-sample rfa')
class T(unittest.TestCase):
    def run_cli(self, d):
        return subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'rfa_streamaudit.py'), d], capture_output=True, text=True)

    def test_formats_latest_flip_found(self):
        import olefile
        with tempfile.TemporaryDirectory() as d:
            for i, s in enumerate(SRC): shutil.copy(s, os.path.join(d, '%d.rfa' % i))
            self.assertEqual(self.run_cli(d).returncode, 0)
            o = olefile.OleFileIO(os.path.join(d, '0.rfa'), write_mode=True)
            b = bytearray(o.openstream('Formats/Latest').read()); b[5000] ^= 0x40
            o.write_stream('Formats/Latest', bytes(b)); o.close()
            r = self.run_cli(d)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn('Formats/Latest', r.stdout)

    def test_trailing_sectors_found(self):
        with tempfile.TemporaryDirectory() as d:
            for i, s in enumerate(SRC): shutil.copy(s, os.path.join(d, '%d.rfa' % i))
            self.assertEqual(self.run_cli(d).returncode, 0)
            with open(os.path.join(d, '0.rfa'), 'ab') as f: f.write(b'\0' * 4096)
            r = self.run_cli(d)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn('unallocated sector', r.stdout)

    def test_foreign_partition_stream_found(self):
        # Revit 2024 rejects this file (CArchiveException 126) while every stream is internally valid: only the id cross-check sees it
        import olefile
        same = [x for x in SRC if olefile.OleFileIO(x).get_size('Partitions/0') == olefile.OleFileIO(SRC[0]).get_size('Partitions/0')]
        allf = sorted(glob.glob(os.path.join(ROOT, 'out', 'all', '2024', 'families', '*', '*.rfa')))
        sz = olefile.OleFileIO(SRC[0]).get_size('Partitions/0')
        donor = [x for x in allf if x != SRC[0] and olefile.OleFileIO(x).get_size('Partitions/0') == sz]
        if not donor: self.skipTest('no equal-size donor')
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'x.rfa'); shutil.copy(SRC[0], p)
            self.assertEqual(self.run_cli(d).returncode, 0)
            dd = olefile.OleFileIO(donor[0]).openstream('Partitions/0').read()
            o = olefile.OleFileIO(p, write_mode=True); o.write_stream('Partitions/0', dd); o.close()
            r = self.run_cli(d)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn('no partition record', r.stdout)

    def test_empty_stream_found(self):
        # a rfa with an empty Global/History (or Formats/Latest, Global/ContentDocuments, Global/PartitionTable, RevitPreview4.0) used to pass the audit
        import olefile
        sys.path.insert(0, ROOT)
        from rvtx import cfbw
        o = olefile.OleFileIO(SRC[0]); S = {'/'.join(x): o.openstream('/'.join(x)).read() for x in o.listdir()}
        for k in ('Global/History', 'Formats/Latest', 'RevitPreview4.0'):
            with tempfile.TemporaryDirectory() as d:
                T = dict(S); T[k] = b''
                with open(os.path.join(d, 'x.rfa'), 'wb') as f: f.write(cfbw.write_rfa(T))
                r = self.run_cli(d)
                self.assertEqual(r.returncode, 1, (k, r.stdout))
                self.assertIn('is empty', r.stdout)

    def test_small_global_gzip_streams_flip_found(self):
        import olefile
        for st in ('Global/PartitionTable', 'Global/History', 'Global/ContentDocuments'):
            with tempfile.TemporaryDirectory() as d:
                p = os.path.join(d, 'x.rfa'); shutil.copy(SRC[0], p)
                self.assertEqual(self.run_cli(d).returncode, 0)
                o = olefile.OleFileIO(p, write_mode=True)
                b = bytearray(o.openstream(st).read()); i = b.find(b'\x1f\x8b\x08') + 14; b[i] ^= 0x40
                o.write_stream(st, bytes(b)); o.close()
                r = self.run_cli(d)
                self.assertEqual(r.returncode, 1, (st, r.stdout))
                self.assertIn(st, r.stdout)

    def test_basicfileinfo_format_field_damage_found(self):
        import olefile
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'x.rfa'); shutil.copy(SRC[0], p)
            self.assertEqual(self.run_cli(d).returncode, 0)
            o = olefile.OleFileIO(p, write_mode=True)
            b = bytearray(o.openstream('BasicFileInfo').read()); i = b.find('Format:'.encode('utf-16le')); self.assertGreater(i, 0)
            b[i] ^= 0x20; o.write_stream('BasicFileInfo', bytes(b)); o.close()
            r = self.run_cli(d)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn('BasicFileInfo lacks', r.stdout)

    def test_multipage_global_stream_valid_and_flip_found(self):
        # nested-family ContentDocuments span several ECC pages (90 KB in real projects): intact must pass (was a false positive), a flip must be found
        import olefile, struct, zlib, random
        sys.path.insert(0, ROOT)
        from rvtx import cfbw, partition as PT, smallstreams as SS
        o = olefile.OleFileIO(SRC[0]); S = {'/'.join(x): o.openstream('/'.join(x)).read() for x in o.listdir()}
        rnd = random.Random(3); raw = bytes(rnd.getrandbits(8) for _ in range(120000))      # incompressible: the stream is well over one page
        co = zlib.compressobj(6, zlib.DEFLATED, -15); z = co.compress(raw) + co.flush()
        st = PT.page_stream(struct.pack('<Q', SS.PREFIX['Global/ContentDocuments']) + PT.GZH + z + struct.pack('<II', zlib.crc32(raw) & 0xFFFFFFFF, len(raw)))
        self.assertGreater(len(st), 70000)
        for flip in (False, True):
            with tempfile.TemporaryDirectory() as d:
                T = dict(S); b = bytearray(st)
                if flip: b[len(b) // 2] ^= 0x40
                T['Global/ContentDocuments'] = bytes(b)
                with open(os.path.join(d, 'x.rfa'), 'wb') as f: f.write(cfbw.write_rfa(T))
                r = self.run_cli(d)
                if flip: self.assertIn('Global/ContentDocuments', r.stdout)
                else: self.assertNotIn('Global/ContentDocuments', r.stdout, r.stdout)

    def test_global_elemtable_flip_found(self):
        import olefile
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'x.rfa'); shutil.copy(SRC[0], p)
            o = olefile.OleFileIO(p, write_mode=True)
            b = bytearray(o.openstream('Global/ElemTable').read()); b[len(b) // 2] ^= 0x40
            o.write_stream('Global/ElemTable', bytes(b)); o.close()
            r = self.run_cli(d)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn('Global/ElemTable', r.stdout)

    def test_mid_partition_member_flip_found(self):
        # a flip inside a later gzip member of Partitions/* (joined() ignores the CRC trailer)
        import olefile
        big = [s for s in SRC if os.path.getsize(s) > 100000] or SRC
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'x.rfa'); shutil.copy(big[0], p)
            o = olefile.OleFileIO(p, write_mode=True)
            n = [x for x in o.listdir() if x[0] == 'Partitions'][0]; n = '/'.join(n)
            b = bytearray(o.openstream(n).read()); b[len(b) // 2] ^= 0xFF
            o.write_stream(n, bytes(b)); o.close()
            r = self.run_cli(d)
            self.assertEqual(r.returncode, 1, r.stdout)

    def test_document_increment_table_flip_found(self):
        import olefile
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'x.rfa'); shutil.copy(SRC[0], p)
            o = olefile.OleFileIO(p, write_mode=True)
            b = bytearray(o.openstream('Global/DocumentIncrementTable').read()); b[24] ^= 0x40  # inside the first gzip member; the non-gzip tail after it is not checkable
            o.write_stream('Global/DocumentIncrementTable', bytes(b)); o.close()
            r = self.run_cli(d)
            self.assertEqual(r.returncode, 1, r.stdout)

    def test_ecc_parity_flip_found(self):
        # flip a parity byte at the end of the last ECC page: the data decodes unchanged, only the parity check sees it
        import olefile
        try:
            sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab')); import ecc  # noqa
        except ImportError:
            self.skipTest('no ecc module')
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'x.rfa'); shutil.copy(SRC[0], p)
            o = olefile.OleFileIO(p, write_mode=True)
            n = '/'.join([x for x in o.listdir() if x[0] == 'Partitions'][0])
            b = bytearray(o.openstream(n).read()); b[-3] ^= 0x01
            o.write_stream(n, bytes(b)); o.close()
            r = self.run_cli(d)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn('ECC', r.stdout)

    def test_preview_flip_found(self):
        import olefile
        with tempfile.TemporaryDirectory() as d:
            for i, s in enumerate(SRC): shutil.copy(s, os.path.join(d, '%d.rfa' % i))
            o = olefile.OleFileIO(os.path.join(d, '1.rfa'), write_mode=True)
            b = bytearray(o.openstream('RevitPreview4.0').read()); b[336] ^= 0xFF
            o.write_stream('RevitPreview4.0', bytes(b)); o.close()
            r = self.run_cli(d)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn('RevitPreview4.0', r.stdout)


A17 = os.path.join(ROOT, 'out', 'all', '2017', 'families', 'Grid Heads', 'M_Grid Head - Circle1.rfa')
B17 = os.path.join(ROOT, 'out', 'all', '2017', 'families', 'Callout Heads', 'M_Callout Head1.rfa')


@unittest.skipUnless(os.path.exists(A17) and os.path.exists(B17), 'needs out/all/2017 public-sample rfa')
class T17(unittest.TestCase):
    def test_foreign_partition_stream_found_4byte(self):
        import olefile
        def run(d): return subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'rfa_streamaudit.py'), d], capture_output=True, text=True)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'x.rfa'); shutil.copy(A17, p)
            self.assertEqual(run(d).returncode, 0)
            donor = olefile.OleFileIO(B17).openstream('Partitions/60').read()
            if len(donor) != olefile.OleFileIO(p).get_size('Partitions/60'): self.skipTest('sample set changed: donor size differs')
            o = olefile.OleFileIO(p, write_mode=True); o.write_stream('Partitions/60', donor); o.close()
            r = run(d)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn('no partition record', r.stdout)
