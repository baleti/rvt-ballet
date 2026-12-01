"""c4x-opusyears 250: a type or family must not be renamable through the PARAMETER route (set_string with param 'Type Name' /
'Family Name' / 'Name', i.e. a ParamValueAString write) behind the co-rename (SymbolInfo.m_name / FamilyBase.m_name + surrogate):
every such op must be refused, or its output must keep each name-mirror pair consistent (savegate name_mirror finds nothing).
Autodesk 2025 Construction template (local corpus): type 407 (surrogate 408), FamilySymbol 83009 (surrogate 122808), family 299184."""
import os, sys
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVT_GEOM='1', RVTBALLET_ENABLE_FAMRENAME='1')
sys.path[:0] = [H, os.path.expanduser('~/src/savegate'), os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
SRC = os.path.expanduser('~/rvt-research/corpus/2025/74_Construction-DefaultMetric.rte')
if not os.path.exists(SRC): print('skip: sample absent'); sys.exit(0)
from rvtballet import edit
from savegate.rvt_elements import mirror_pairs
b0 = open(SRC, 'rb').read(); p0 = mirror_pairs(b0); bad = []
for eid in (407, 83009, 299184):
    for prm in ('Type Name', 'Family Name', 'Name'):
        try: out = edit.apply_full(b0, [edit.validate_op({'op': 'set_string', 'eid': eid, 'param': prm, 'value': 'c250 %s' % prm})])[0]
        except Exception as e: print(eid, repr(prm), 'refused |', str(e)[:140]); continue
        p1 = mirror_pairs(out); br = [a for a, (s, n, m) in p0.items() if n == m and a in p1 and p1[a][1] != p1[a][2]]
        ch = [a for a in p0 if a in p1 and p1[a][1] != p0[a][1]]
        print(eid, repr(prm), 'ACCEPTED | renamed pairs', ch, 'half renames', br)
        if br: bad.append((eid, prm, br))
assert not bad, bad
print('ok')
