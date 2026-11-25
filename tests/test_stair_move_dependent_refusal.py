"""Scene-free: a stair move is refused when a FamilyInstance that depends on the stair is not a railing baluster (category -2000127).
Uses a fake editor; no .rvt needed. Guards rvtballet.edit._move_stair (c6x-rvtwrite item 69). Not fail-first: pins existing behaviour."""
import sys, os, types
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import edit
CLS = {1: 'StairsElement', 2: 'FamilyInstance'}
class E:
    def trace(self, e): return (7, 0, {'class': CLS[e]}, [])
def mk(): return types.SimpleNamespace(g=types.SimpleNamespace(W=8, pn=7, e=E()), dependents=lambda e: [2] if e == 1 else [], ex_hdr={})
def run(cat):
    edit._fi_category = lambda ed, n: cat
    try: edit._move_stair(mk(), {'eid': 1, 'dx': 1.0, 'dy': 0.0, 'dz': 0.0}); return ''
    except edit.EditError as x: return str(x)
    except Exception as x: return 'OTHER:' + type(x).__name__
for cat, name in ((-2000023, 'door'), (-2000014, 'window'), (-2000151, 'generic model'), (-2001000, 'furniture')):
    m = run(cat); assert 'depends on the stair' in m and 'nothing changed' in m, (name, m)
m = run(-2000127); assert 'depends on the stair' not in m, ('baluster must pass this guard', m)
print('ok')
