import glob, os, subprocess, sys, tempfile, unittest, zlib
from rvtx import elemtable as ET

SRC = os.environ.get('RVTX_SAMPLE_2022')      # opt-in: a 4-byte-id (<= 2023) project with nested families, e.g. the Autodesk rst_basic 2022 sample
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def table_ids(path):
    import olefile
    o = olefile.OleFileIO(path); d = o.openstream('Global/ElemTable').read(); o.close()
    t = zlib.decompressobj(31).decompress(d[d.find(b'\x1f\x8b'):]); body = t[:len(t) - len(ET.TRAILER_TABLE4) - 12]; h = len(body) % 28
    return [int.from_bytes(body[h + k:h + k + 4], 'little') for k in range(0, len(body) - h, 28)]


@unittest.skipUnless(SRC and os.path.exists(SRC), 'set RVTX_SAMPLE_2022 to a 4-byte-id project with nested families')
class T(unittest.TestCase):
    def test_no_wrapped_id_zero(self):
        # 2026-12-03: the 0xFFFFFFFF terminator of 4-byte-id nested documents leaked into max(id): the new AssemblyCodeTable got id 2**32, written as 0 (12 nested families per year had an id-0 ElemTable row)
        with tempfile.TemporaryDirectory() as out:
            subprocess.run([sys.executable, os.path.join(ROOT, 'bin', 'rvt-extract'), '--only', 'families', '--out', out, '--match', os.environ.get('RVTX_NESTED_MATCH', 'timber_door'), SRC], check=True, capture_output=True)
            fs = glob.glob(os.path.join(out, 'families', '**', '*.rfa'), recursive=True)
            self.assertTrue(fs)
            for f in fs: self.assertNotIn(0, table_ids(f), f)


if __name__ == '__main__': unittest.main()
