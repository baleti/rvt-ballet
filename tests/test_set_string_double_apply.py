"""c6x-rvtread 391: set_string (Level name, Autodesk 2024 Construction template) applied to its own output: same op is refused (match no longer holds) or byte-identical; a re-apply with match=new value is byte-identical."""
import os, sys
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
from rvtballet import edit
import rvt_entities
S = os.path.expanduser('~/rvtfix/corpus/2024/71_Construction-DefaultMetric.rte')
if not os.path.exists(S): print('skip'); sys.exit(0)
E = 5877
old = [v for k, v in rvt_entities.extract(S, slim=lambda c: c == 'Level')['recs'].items() if k[0] == E][0]['fields']['m_text']
mk = lambda m, v: [edit.validate_op({'op': 'set_string', 'eid': E, 'field': 'DatumPlane.m_text', 'value': v, 'match': m})]
buf = open(S, 'rb').read()
o1, _ = edit.apply_full(buf, mk(old, 'IdemLvl'))
try: o2, _ = edit.apply_full(o1, mk(old, 'IdemLvl')); r1 = 'identical' if o2 == o1 else 'DIFFERS'
except edit.EditError: r1 = 'refused'
assert r1 in ('identical', 'refused'), r1
o3, _ = edit.apply_full(o1, mk('IdemLvl', 'IdemLvl')); assert o3 == o1, 'set to same value changed bytes'
print('same op on output:', r1, '; match=new value: byte-identical'); print('OK')
