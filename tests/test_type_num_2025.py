"""c6x-opusfams 2026-11-25: set_type_num year gate includes 2025 (Revit 2025 VM judge1 PASS of_tt25: Snowdon HVAC 2025 type 1520245 Height 0.0078125,
open clean, API readback exact, only the edited type differs, 1 of 10191). Must be accepted on that sample, value read back; 2022 stays refused (test_type_num_year_guard)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_ENABLE_TYPEPARAM'] = '1'; os.environ.pop('RVTBALLET_TYPENUM_ANY_YEAR', None)
from rvtballet import edit, save
f = os.path.expanduser('~/rvt-research/corpus/2025/48_Snowdon_Towers_Sample_HVAC.rvt')
if not os.path.exists(f) or not save._import(): print('skip'); sys.exit(0)
buf = open(f, 'rb').read(); op = edit.validate_op({'op': 'set_type_num', 'eid': 1520245, 'param': 'Height', 'value': 0.0078125})
out = edit.apply_full(buf, [op], src=f)[0] if 'src' in edit.apply_full.__code__.co_varnames else edit.apply_full(buf, [op])[0]
got = save._read_params(out)[1520245]; got = got.get('params', got)
assert abs(got.get('Height|Double', got.get('Height')) - 0.0078125) < 1e-12, got.get('Height|Double')
print('ok: 2025 accepted, Height read back 0.0078125')
