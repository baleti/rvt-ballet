"""# RVT_TEST_TIMEOUT=3600. c7x-opusmoves queue 166: family instances name floors through m_otherId (geometry joins) and m_targetId
(attachments), never through m_hostId, so the host maps (edit._hosted_on, save hosting map) do not see them. A floor move must still be
refused, today by the attached rule (_refuse_attached) and the floor-hosts rule. Measured on the Autodesk Snowdon Towers Structural 2024
sample (13/13 such floors refused). This test keeps one floor per field refused, so relaxing either rule cannot open the gap silently.
Product backend (rvtedit, as the CLI). Skips when the sample is absent."""
import os, sys, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVT_CORE_NOCACHE='1')
for k in ('RVTBALLET_MOVE_ANY', 'RVTBALLET_ROOF_COMOVE'): os.environ.pop(k, None)
from rvtballet import edit
B = os.path.expanduser(os.environ.get('SNOWDON_STRUCT_2024', '~/rvt-research/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt'))
if not os.path.isfile(B): print('skip'); sys.exit(0)
CASES = [(670055, 'm_otherId', 'attached'), (722041, 'm_targetId', 'hosts elements')]
buf = open(B, 'rb').read(); h = hashlib.sha256(buf).hexdigest()
for eid, fld, want in CASES:
    try:
        edit.apply_full(buf, [edit.validate_op({'op': 'move', 'eid': eid, 'dx': 1.0})]); r = None
    except edit.EditError as x: r = str(x)
    assert r is not None, 'ESCAPE: floor %d (named by FIs via %s) move accepted' % (eid, fld)
    assert want in r, (eid, r[:200])
    assert hashlib.sha256(buf).hexdigest() == h
    print('refused', eid, fld, ':', r[:100])
print('pass')
