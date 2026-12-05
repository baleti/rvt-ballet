"""rvt_entities.ecc_bad_pages / extract()['ecc_bad']: zero-filling live partition bytes (gzip CRC cannot see it when it hits compressed data
pages' ECC) must be reported; the clean Autodesk sample must report {}. Regression for c7x-rvtread queue 61/62 (reader gave silently wrong data).
Run: python3 tests/test_ecc_bad_pages.py"""
import os, sys, glob, shutil, tempfile
here = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, here)
import olefile, rvt_entities as R, rvt_scan as S
f = sorted(glob.glob(os.path.join(here, 'samples', '*.RVT')) + glob.glob(os.path.join(here, 'samples', '*.rvt')))
if not f: print('SKIP no sample'); sys.exit(0)
assert R.ecc_bad_pages(S.load(f[0])[0]) == {}, 'false positive on the clean sample'
t = tempfile.mkdtemp(); p = os.path.join(t, 'z.rvt'); shutil.copy(f[0], p)
o = olefile.OleFileIO(p, write_mode=True)
pn = max(('/'.join(e) for e in o.listdir(streams=True) if e[0] == 'Partitions'), key=lambda n: o.get_size(n))
d = bytearray(o.openstream(pn).read()); mid = len(d) // 2
d[mid:mid + 4096] = bytes(4096); o.write_stream(pn, bytes(d)); o.close()
bad = R.ecc_bad_pages(S.load(p)[0])
shutil.rmtree(t)
assert bad.get(pn, 0) >= 1, 'zero-filled run not reported: %r' % bad
print('PASS', bad)
