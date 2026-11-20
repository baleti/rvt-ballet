"""set_string Comments with non-ASCII (umlaut, CJK, RTL, combining) on Autodesk Construction templates 2024-2026: readback equals the value and no other element changes. python tests/test_edit_unicode_years.py"""
import os, sys, glob, tempfile
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
import rvt_params
from rvtballet import edit
g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})
def params(b):
    d = tempfile.mkdtemp(); p = d + '/x.rte'; open(p, 'wb').write(b); return rvt_params.params(p)
V = ('Gebäude Ünïcode ß', '日本語テスト', 'שלום עולם', 'é combining', 'tab\there')
n = 0
for y in (2024, 2025, 2026):
    fs = glob.glob(os.path.expanduser('~/rvt-research/corpus/%d/*Construction-DefaultMetric.rte' % y))
    if not fs: continue
    buf = open(fs[0], 'rb').read(); P0 = rvt_params.params(fs[0])
    E = next((e for e, d in P0.items() if g(d).get('Comments') == ''), None)
    if E is None: continue
    for v in V:
        try: out, _ = edit.apply_full(buf, [edit.validate_op({'op': 'set_string', 'eid': E, 'param': 'Comments', 'value': v})])
        except edit.EditError as e: print(y, repr(v), 'refused:', str(e)[:60]); continue
        P = params(out); assert g(P[E]).get('Comments') == v, (y, v, g(P[E]).get('Comments'))
        bad = [e for e in P0 if e != E and (e not in P or g(P0[e]) != g(P[e]))]; assert not bad, (y, v, bad[:5]); n += 1
    print(y, 'done')
assert n; print('OK', n)
