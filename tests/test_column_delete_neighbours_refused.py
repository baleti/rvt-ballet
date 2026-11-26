"""# RVT_TEST_TIMEOUT=900. c6x-rvtwrite item 136: Autodesk Snowdon Structural 2024 column 606069 is named by the GCSTracker (m_colGridMap) and 7 neighbour
FamilyInstances (m_geomSteps/m_refs/m_pCurveDriver). With the dangling net bypassed the strict Revit 2024 judge (rvt_judge1) FAILED: 6 untouched elements differ
(4 framing members lose Start/End Attachment Type and change Cut Length/Volume, 2 Floors change Area/Volume). So the delete must be refused. Local sample; skip when absent."""
import os, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, R)
F = os.path.expanduser('~/rvt-research/corpus/2024/43_Snowdon_Towers_Sample_Structural.rvt')
if not os.path.exists(F): print('skip'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1')
for p in ('~/rvt-research', '~/rvt-research/write-lab'): sys.path.insert(0, os.path.expanduser(p))
from rvtballet import edit
buf, _ = edit.apply_full(open(F, 'rb').read(), [edit.validate_op({'op': 'delete', 'eid': 869210})])      # its tag first (else refused for the tag)
try: edit.apply_full(buf, [edit.validate_op({'op': 'delete', 'eid': 606069})]); print('FAIL: accepted'); sys.exit(1)
except edit.EditError as e: assert 'still name elements' in str(e), e
print('OK column 606069 refused')
