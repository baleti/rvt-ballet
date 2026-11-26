"""Raw dangling-reference check for delete outputs (c1x-rvtdel item 158). For each allowlisted delete class on a sample, an ACCEPTED delete must leave no surviving record whose raw field text mentions EID(<removed id>) unless the source record already did and is itself removed. Prints survivors that newly dangle (usage: python tools/rvt_dangling_raw.py SAMPLE [per_class])."""
import os, sys, re, tempfile, collections
_T = tempfile.mkdtemp(); os.environ.update(SAVEGATE_JOURNAL=_T + '/j', SAVEGATE_CACHE=_T + '/c', RVTBALLET_SNAPSHOT_CACHE=_T + '/snap', RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ENABLE_DELETE='1')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for p in (os.path.expanduser('~/rvt-research'), os.path.expanduser('~/rvt-research/write-lab')): sys.path.insert(0, p)
from rvtballet import save, edit
import rvt_xcache, rvt_params
SRC = sys.argv[1]; N = int(sys.argv[2]) if len(sys.argv) > 2 else 2
d = save.SaveSessions().doc('m', SRC); R0 = rvt_xcache.get_x(SRC)['recs']; pat = re.compile(r'EID\((\d+)\)')
refs0 = {int(k[0]): set(int(x) for x in pat.findall(str(r.get('fields')))) for k, r in R0.items()}
by = collections.defaultdict(list)
for k in R0:
    if k[1] in edit.DELETE_VM_VERIFIED: by[k[1]].append(int(k[0]))
ONLY = set(os.environ.get('CLASSES', '').split(',')) - {''}   # optional: only these classes
START = sys.argv[3] if len(sys.argv) > 3 else ''      # resume: only classes sorting after START
for cls, ids in sorted(by.items()):
    if cls <= START: continue
    if ONLY and cls not in ONLY: continue
    for eid in ids[:N]:
        try: nb, dl = edit.apply_full(d.buf, [edit.validate_op({'op': 'delete', 'eid': eid})])
        except edit.EditError: continue
        o = os.path.join(_T, 'o.rvt'); open(o, 'wb').write(nb); R1 = rvt_xcache.get_x(o)['recs']; gone = set(int(x) for x in dl)
        bad = [(int(k[0]), k[1], sorted(gone & set(int(x) for x in pat.findall(str(r.get('fields'))))))
               for k, r in R1.items() if int(k[0]) not in gone and gone & set(int(x) for x in pat.findall(str(r.get('fields'))))]
        print(cls, eid, 'removed', len(gone), 'raw-dangling', len(bad), bad[:4], flush=True)
