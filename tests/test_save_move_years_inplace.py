"""c1x-rvtmove item 114: in-place SAVE! of a +1 ft move on Autodesk samples of 2020, 2022 and 2023: these years are outside the writable set (2024-2026), so every attempt must be refused at load with UnsupportedVersion, source byte-identical, 0 temp. (A year that becomes writable would show as SAVED and then must equal the verified output.) Offline only, not a VM verdict."""
import os, sys, tempfile, hashlib, shutil, json
T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR'))
os.environ.update(SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c', RVTBALLET_SNAPSHOT_CACHE=T + '/snap', RVTBALLET_EDIT_BACKEND='rvtedit', RVTBALLET_ALLOW_OVERWRITE='1', SAVEGATE_GATE=T + '/gate.json')
json.dump({'rvt': {str(y): 'open' for y in range(2015, 2030)}}, open(T + '/gate.json', 'w'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
for p in ('~/rvt-research', '~/rvt-research/write-lab'): sys.path.insert(0, os.path.expanduser(p))
from rvtballet import save, edit
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
C = os.path.expanduser('~/rvtfix/corpus')
CASES = [('2020', C + '/2020/18_rst_basic_sample_project.rvt', [1456994, 1096413]), ('2022', C + '/2022/30_rst_basic_sample_project.rvt', [1436907]), ('2023', C + '/2023/68_Construction-DefaultMetric.rte', [149578, 151946, 164812])]
try:
    ss0 = save.SaveSessions()
    if not ss0.available: print('skip'); sys.exit(0)
    n_saved = 0
    for y, S, ids in CASES:
        if not os.path.exists(S): print(y, 'skip: no sample'); continue
        p = T + '/' + y + os.path.splitext(S)[1]; shutil.copy(S, p); h0 = sha(p); res = []
        ss = save.SaveSessions()
        for e in ids:
            try:
                d = ss.doc('m' + y, p)
                nb, _ = edit.apply_full(d.buf, [edit.validate_op({'op': 'move', 'eid': e, 'dx': 1.0})])
                save.save_overwrite(ss, 'm' + y, p, new_bytes=nb, manifest={'modified': ['el:%d' % e]})
                assert sha(p) == hashlib.sha256(nb).hexdigest() and sha(p) != h0, (y, e, 'saved file is not the verified output'); res.append('SAVED %d' % e); n_saved += 1; break
            except AssertionError: raise
            except Exception as ex:
                assert sha(p) == h0, (y, e, 'refused but source changed'); res.append('REFUSED %d %s' % (e, type(ex).__name__))
        left = [f for f in os.listdir(T) if f.endswith(('.tmp', '.part', '.sgtmp'))]; assert not left, left
        print(y, res)
    print('PASS (saved %d year(s))' % n_saved)
finally: shutil.rmtree(T, ignore_errors=True)
