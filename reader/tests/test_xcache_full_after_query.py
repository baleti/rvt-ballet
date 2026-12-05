"""c7x-opusmoves q90 (severity 1): rvt_xcache.get_x / get_x_ro must return FULL records even when rvt_decode was imported first in geometry-skip
mode (a fastquery query before any rvt_xcache import: measured trigger, one collect()). Before the fix, FamilyInstance 664895 of the Autodesk Structural 2024 sample came back cut at
GeomTable ('<geometry not decoded>', no m_endStructId) and the edit guards / gate record fingerprints silently saw less. Also: the skip mode is
restored afterwards (queries keep their speed). Autodesk sample only; skipped when absent."""
import os, sys, shutil, tempfile
os.environ.pop('RVT_GEOM', None); os.environ['RVT_CORE_NOCACHE'] = '1'
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
F = os.path.expanduser('~/rvt-research/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt')
if not os.path.exists(F): print('skip'); sys.exit(0)
RB = os.path.expanduser(os.environ.get('RVTBALLET_SRC', '~/src/rvt-ballet'))
if not os.path.isdir(os.path.join(RB, 'rvtballet')): print('skip (needs rvt-ballet fastquery for the real trigger)'); sys.exit(0)
sys.path.insert(0, RB)
from rvtballet import fastquery as fq
fq.collect(F, cls='Level', names=False)      # the real trigger: a query imports the decoder first (geometry-skip mode)
sys.path.insert(0, os.environ.get('XCACHE_DIR', R))
import rvt_decode as D, rvt_xcache
assert D.Dec.STOP, 'premise: after a query the decoder is in skip mode (got %r)' % (D.Dec.STOP,)
d = tempfile.mkdtemp()
try:
    for fn in (rvt_xcache.get_x_ro, rvt_xcache.get_x):
        a = os.path.join(d, '%s.rvt' % fn.__name__); shutil.copy(F, a)
        r = [v for k, v in fn(a)['recs'].items() if int(k[0]) == 664895]
        assert len(r) == 1 and 'm_endStructId' in str(r[0].get('fields')), '%s returned a geometry-cut record for 664895' % fn.__name__
        assert D.Dec.STOP, 'skip mode not restored after %s' % fn.__name__
        print('OK', fn.__name__)
finally: shutil.rmtree(d)
print('pass')
