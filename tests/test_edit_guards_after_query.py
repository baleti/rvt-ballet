"""# RVT_TEST_TIMEOUT=1800. c7x-opusmoves q90 (severity-1 ESCAPE, process-state dependent guards): rvt_decode fixes its geometry STOP list from
RVT_GEOM when it is first IMPORTED. A fastquery query imports it before rvt_xcache sets RVT_GEOM=1, so in the same process every later
want_all extraction cut records at GeomTable and dropped the nested objects after it (FamilyInstance m_endStructId, ...). The edit guards that
scan record fields then saw nothing: Autodesk Structural 2024 sample, framing 611336 (end-attached framing 664895), rvtedit move: refused in a
fresh process, ACCEPTED after one collect() in the same process (a viewer/server that queries and then edits). Fails without
edit._full_decode_on (accepted), passes with it (refused, decoder mode restored, source untouched). Autodesk sample only; skipped when absent."""
import os, sys, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.pop('RVT_GEOM', None)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVT_CORE_NOCACHE='1')
for k in ('RVTBALLET_MOVE_ANY', 'RVTBALLET_ATTACH_CHECK'): os.environ.pop(k, None)
F = os.path.expanduser('~/rvt-research/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt')
if not os.path.exists(F): print('skip'); sys.exit(0)
from rvtballet import fastquery as fq
fq.collect(F, cls='Level', names=False)      # the query that imports the decoder first
import rvt_decode
stop0 = rvt_decode.Dec.STOP
assert stop0, 'premise: after a query the process decoder should be in geometry-skip mode (got STOP=%r); test no longer reproduces the order' % (stop0,)
from rvtballet import edit
buf = open(F, 'rb').read(); h = hashlib.sha256(buf).hexdigest()
try: edit.apply_full(buf, [edit.validate_op({'op': 'move', 'eid': 611336, 'dx': 1.0})]); r = None
except (edit.EditError, NotImplementedError) as x: r = str(x)
assert hashlib.sha256(open(F, 'rb').read()).hexdigest() == h, 'source changed'
assert r and '664895' in r and 'attached' in r, 'ESCAPE: after a query in the same process, move of framing 611336 (attached 664895) was not refused: %r' % r
assert rvt_decode.Dec.STOP == stop0, 'decoder mode not restored after the edit: %r' % (rvt_decode.Dec.STOP,)
print('OK refused after query:', r[:140]); print('pass')
