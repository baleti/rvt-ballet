"""c4x-opusyears 202: renaming a type that has a partition surrogate (SysMullionFamSym 378 -> FamSymSurrogate 379, Structural 2024 pair
c1xmatas) must be refused: Revit renames both records (strict twin c202_MR/RM FAIL, 379 stale in our output). Also refused: renaming the
surrogate itself, and any rename on the wledit backend (where none of the rename checks run). A FamilySymbol with no surrogate and no
mirroring record stays renamable. Needs ~/c2x-diff/c1xmatas/base.rvt; skips if absent."""
import os, sys
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.expanduser('~/c2x-diff/c1xmatas/base.rvt')
if not os.path.exists(B): print('skip: pair absent'); sys.exit(0)
os.environ['RVT_GEOM'] = '1'
sys.path[:0] = [H, os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from rvtballet import edit
import rvt_xcache
buf = open(B, 'rb').read()


def ren(eid, backend='rvtedit', val='c202 test name'):
    os.environ['RVTBALLET_EDIT_BACKEND'] = backend
    return edit.apply_full(buf, [edit.validate_op({'op': 'set_string', 'eid': eid, 'field': 'SymbolInfo.m_name', 'value': val})])


bad = 0
for lab, eid, be in (('type with surrogate', 378, 'rvtedit'), ('surrogate itself', 379, 'rvtedit'), ('wledit backend', 378, 'wledit')):
    try: ren(eid, be); print('FAIL accepted:', lab); bad += 1
    except edit.EditError as e: print('refused', lab, '|', str(e)[:90])
assert open(B, 'rb').read() == buf

# control: a FamilySymbol with no surrogate and nothing mirroring it is still renamable
recs = rvt_xcache.get_x(B)['recs']
mirrored = {str(v.get('fields', {}).get('m_elemId')) for k, v in recs.items() if k[1] in ('FamSymSurrogate', 'FamilySurrogate')}
cand = [k[0] for k, v in recs.items() if k[1] == 'FamilySymbol' and str(v.get('fields', {}).get('m_partitionSurrogateId', 'None')) in edit._NONE_EIDS
        and 'EID(%d)' % k[0] not in mirrored]
ok = None
for eid in sorted(cand)[:20]:
    try: ren(eid, val='c202 ctl %d' % eid); ok = eid; break
    except edit.EditError as e:
        if 'surrogate' in str(e) or 'mirrors' in str(e): print('FAIL over-refused', eid, str(e)[:90]); bad += 1; break
print('control renamable:', ok, '(of %d candidates)' % len(cand))
assert ok is not None or not cand, 'no plain FamilySymbol renamable'
assert bad == 0, bad
print('ok')
