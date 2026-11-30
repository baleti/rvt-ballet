"""c4x-opusyears 213: on Revit 2025 samples a type and its FamSymSurrogate live in DIFFERENT partitions (census 212: 2025 Structural
468/468, HVAC 96/96 split), so the same-partition co-rename refuses the rename. Opt-in RVTBALLET_RENAME_COPAIR_SPLIT=1 adds the surrogate
rename as its own per-partition pass: both records get the new name in one save. Default (no opt-in) must stay a clean refusal with the
source untouched. Autodesk sample: 2025 Snowdon Towers Structural, mullion type 378 / surrogate 379. Skips if the sample is absent."""
import os, sys, tempfile
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = os.path.expanduser('~/rvt-research/corpus/2025/49_Snowdon_Towers_Sample_Structural.rvt')
if not os.path.exists(B): print('skip: sample absent'); sys.exit(0)
os.environ.update(RVT_GEOM='1', RVTBALLET_EDIT_BACKEND='rvtedit')
sys.path[:0] = [H, os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from rvtballet import edit
import rvt_xcache
buf = open(B, 'rb').read()
op = lambda v: [edit.validate_op({'op': 'set_string', 'eid': 378, 'field': 'SymbolInfo.m_name', 'value': v})]
bad = 0
os.environ.pop('RVTBALLET_RENAME_COPAIR_SPLIT', None)
try: edit.apply_full(buf, op('c213 default')); print('FAIL default accepted a split-pair rename'); bad += 1
except edit.EditError as e: print('default refused |', str(e)[:100]); bad += 0 if 'different partitions' in str(e) else 1
assert open(B, 'rb').read() == buf
os.environ['RVTBALLET_RENAME_COPAIR_SPLIT'] = '1'
try:
    out = edit.apply_full(buf, op('c213 split'))[0]
    tf = tempfile.mkdtemp() + '/s.rvt'; open(tf, 'wb').write(out)
    r = rvt_xcache.get_x(tf)['recs']; r0 = rvt_xcache.get_x(B)['recs']
    tn = [((v['fields'].get('m_symbolInfo') or {}).get('obj') or {}).get('m_name') for k, v in r.items() if k[0] == 378]
    sn = [v['fields'].get('m_name') for k, v in r.items() if k == (379, 'FamSymSurrogate')]
    print('type', tn, 'surrogate', sn, 'recs', len(r0), len(r))
    if tn != ['c213 split'] or sn != ['c213 split'] or len(r) != len(r0): print('FAIL split co-rename readback'); bad += 1
except edit.EditError as e: print('FAIL split refused |', str(e)[:100]); bad += 1
finally: os.environ.pop('RVTBALLET_RENAME_COPAIR_SPLIT', None)
assert open(B, 'rb').read() == buf
assert bad == 0, bad
print('ok')
