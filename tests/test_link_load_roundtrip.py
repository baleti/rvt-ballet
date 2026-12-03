"""c1x-rvtlink (reload half changed by c6x-opusfams 2026-12-03: reload of a type our unload stubbed is now refused): set_link_load unload then reload restored the original DECODED content (rvt_diff 2026-11-15: 0 differing byte runs, 0 elements changed; stored bytes differ by re-compression, so not asserted byte-equal). Snowdon HVAC 2024 local seed (skipped if absent)."""
import os, sys
SEED = os.path.expanduser('~/c5x-link/al/seed.rvt')
if not os.path.exists(SEED): print('SKIP: no seed'); sys.exit(0)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_ENABLE_LINKPATH'] = os.environ['RVTBALLET_ENABLE_LINKLOAD'] = '1'
from rvtballet import edit
buf = open(SEED, 'rb').read()
for eid in (1363937, 1362428):
    u = edit.apply(buf, [{'op': 'set_link_load', 'eid': eid, 'value': False}])
    try: edit.apply(u, [{'op': 'set_link_load', 'eid': eid, 'value': True}]); raise SystemExit('reload of a stubbed link type accepted')      # c6x-opusfams 2026-12-03: unload stubs the extents cache like Revit; reload of a stubbed type is refused (OPUS-FAMS 46)
    except edit.EditError as e: assert 'stub' in str(e), e
    assert u != buf, 'unload NO-OP'
    print(eid, 'unload changed, reload of the stubbed type refused')
print('done')
# no-op: loading an already loaded link must be refused (file untouched), not silently rewritten
try:
    edit.apply(buf, [{'op': 'set_link_load', 'eid': 1363937, 'value': True}]); raise SystemExit('no-op load accepted')
except edit.EditError as e: assert 'nothing to change' in str(e), e
print('OK no-op refused')
