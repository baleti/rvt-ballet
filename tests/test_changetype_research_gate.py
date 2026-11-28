"""c3x-opusjudge 2026-11-28: change_type is refused unless RVTBALLET_CHANGETYPE_RESEARCH=1, even with RVTBALLET_ENABLE_CHANGETYPE=1.
VM proof (Revit 2024, Autodesk Structural sample): a byte-level type change keeps the OLD type geometry (instance bbox equals the unedited file,
Revit's ChangeTypeId twin differs), for derived-symbol instances and for non-derived 671837 even with m_symbolId and m_masterSymbolId re-pointed,
and joined elements are not recomputed. Fails without the gate (accepted). Sample; skipped when absent."""
import os, sys
os.environ.pop('RVTBALLET_CHANGETYPE_RESEARCH', None)
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_ENABLE_CHANGETYPE'] = '1'
os.environ['RVTBALLET_CHANGETYPE_JOINED'] = '1'; os.environ['RVTBALLET_CHANGETYPE_DERIVED_INST'] = '1'      # only the research gate may refuse here
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
D = os.path.expanduser('~/rvt-research/corpus/2024')
F = [os.path.join(D, n) for n in os.listdir(D) if n.endswith('Sample_Structural.rvt')] if os.path.isdir(D) else []
if not F: print('skip: sample absent'); sys.exit(0)
from rvtballet import edit
try:
    edit.apply_full(open(F[0], 'rb').read(), [edit.validate_op({'op': 'change_type', 'eid': 671837, 'type_eid': 677653})])
    raise SystemExit('FAIL: change_type accepted without RVTBALLET_CHANGETYPE_RESEARCH=1')
except edit.EditError as e:
    assert 'OLD type geometry' in str(e), str(e)
    print('OK research gate refuses:', str(e)[:90])
