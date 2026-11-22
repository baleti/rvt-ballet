"""c1x-rvttype: a type edit whose output cannot be read back is refused (EditError), not returned. Repro: set_type_yesno create bypassed onto the 2025 Autodesk HVAC sample (symbol 579392) used to return an output where the reader loses the element. Needs a local 2025 sample; skips otherwise."""
import os, sys
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.expanduser('~/rvt-research/corpus/2025/48_Snowdon_Towers_Sample_HVAC.rvt')
if not os.path.exists(P): print('skip: 2025 sample absent'); sys.exit(0)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_TYPEYESNO='1', RVT_GEOM='1')
sys.path[:0] = [H, os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
from rvtballet import edit
src = open(edit.__file__).read().replace("if fy != 2024: raise EditError('yes/no create", "if False: raise EditError('yes/no create")
assert src != open(edit.__file__).read(), 'gate line moved'
ns = dict(edit.__dict__); exec(compile(src, edit.__file__, 'exec'), ns)      # copy of the module with only the year gate removed (test-only bypass)
try: ns['apply_full'](open(P, 'rb').read(), [edit.validate_op({'op': 'set_type_yesno', 'eid': 579392, 'pid': -1019013, 'value': 1})]); print('FAIL unreadable output accepted'); sys.exit(1)
except edit.EditError as e: print('refused:', str(e)[:90])
except Exception as e:
    if type(e).__name__ == 'EditError': print('refused:', str(e)[:90])
    else: raise
