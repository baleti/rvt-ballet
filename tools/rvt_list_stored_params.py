#!/usr/bin/env python3
"""rvt_list_stored_params.py FILE EID [EID...]: READ-ONLY. For each element print the parameter ids stored on it per value kind
(ParamValueDouble / Integer / AString ...), the same trace that rvt-ballet edit --set-num / --set-string uses to resolve a parameter NAME,
so a set_num candidate can be found without guessing. Never writes; Autodesk samples or synthetic files only when committed outputs are shared."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtballet import edit
for p in (edit.EL, edit.WL, os.path.expanduser('~/rvt-research')):
    if p not in sys.path: sys.path.insert(0, p)
os.environ.setdefault('RVT_GEOM', '1')
import rvtedit
def main(argv):
    if len(argv) < 3: print(__doc__); return 2
    ed = rvtedit.Edit(argv[1])
    for eid in map(int, argv[2:]):
        try: log = ed.g.e.trace(eid)[3]
        except Exception as e: print('%d\tERROR\t%s' % (eid, type(e).__name__)); continue
        by = {}
        for l in log:
            f = str(l[1])
            if f.startswith('ParamValue') and f.endswith('.m_paramId'):
                v = edit._eid_val(l[4])
                if v is not None: by.setdefault(f[len('ParamValue'):-len('.m_paramId')], []).append(v)
        print('%d\t%s' % (eid, '  '.join('%s=%s' % (k, ','.join(map(str, v))) for k, v in sorted(by.items())) or '(none)'))
    return 0
if __name__ == '__main__': sys.exit(main(sys.argv))
