"""c4x-opusyears 226: apply_full must refuse ops that carry internal '_' keys (_surrogate_of, _copair, _copair_split). The 213 split
co-rename routes an op with _surrogate_of straight to a FamilySurrogateBase.m_name rewrite that skips the rename pair checks, so a
library caller bypassing validate_op could rename a surrogate without its type. Synthetic: the refusal comes before any file parse."""
import os, sys
H = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, H)
from rvtballet import edit
bad = 0
for op in ({'op': 'set_string', 'eid': 379, 'field': 'FamilySurrogateBase.m_name', 'value': 'x', 'match': None, '_surrogate_of': 378},
           {'op': 'set_string', 'eid': 378, 'field': 'SymbolInfo.m_name', 'value': 'x', '_copair': [379]}):
    try: edit.apply_full(b'\0' * 4096, [op]); print('FAIL accepted', sorted(op)); bad += 1
    except edit.EditError as e:
        ok = 'internal key' in str(e); print('refused' if ok else 'FAIL wrong refusal', '|', str(e)[:90]); bad += 0 if ok else 1
    except Exception as e: print('FAIL not refused up front |', type(e).__name__, str(e)[:80]); bad += 1
assert bad == 0, bad
print('ok')
