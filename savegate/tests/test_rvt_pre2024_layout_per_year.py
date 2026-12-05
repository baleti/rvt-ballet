"""RVT sniff: once a pre-2024 year is made writable (research/future), its 12-byte partition layout and Contents byte 26 are the EXPECTED layout for that year,
while the same file relabelled as 2024 (expects 16-byte records / Contents 27) is still refused. Skips when the local Autodesk corpus is absent."""
import os, sys, glob
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
from savegate import adapters as a
files = {y: glob.glob(os.path.expanduser('~/rvt-research/corpus/%s/*rst_basic*.rvt' % y)) for y in ('2020', '2021', '2022', '2023')}
if not any(files.values()): print('skip: no corpus'); sys.exit(0)
def test_pre2024_layout_per_year():
    old = a.RVT_WRITABLE
    try:
        for y, fs in files.items():
            if not fs: continue
            buf = open(fs[0], 'rb').read()
            a.RVT_WRITABLE = old
            try: a.RvtAdapter().sniff(buf); raise AssertionError('shipped gate must still refuse %s' % y)
            except a.UnsupportedVersion: pass
            a.RVT_WRITABLE = old + (y,)
            assert a.RvtAdapter().sniff(buf) == y
            sizes = a.RVT_RECORD_SIZES; a.RVT_RECORD_SIZES = {}      # a 2024-style expectation ({16}) must reject this file
            try:
                try: a.RvtAdapter().sniff(buf); raise AssertionError('relabel as 16-byte layout accepted')
                except a.UnsupportedVersion: pass
            finally: a.RVT_RECORD_SIZES = sizes
    finally: a.RVT_WRITABLE = old
if __name__ == '__main__': test_pre2024_layout_per_year(); print('ok')
