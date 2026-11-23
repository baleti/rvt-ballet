# c4x-opusyears (helper of tests/test_pre2024_save_as_self.py): safety item 'writer never overwrites its input' per year: product SAVE AS with a pending Comments edit, destination = the source itself,
# a hard link to it, a symlink to it, a '/./' alias. Expected: refused (BadDest), source byte-identical, no new or temp files in the directory.
import os, sys, glob, shutil, hashlib
y, pat = sys.argv[1], sys.argv[2]; W = os.path.join(__import__('tempfile').mkdtemp(), y); shutil.rmtree(W, ignore_errors=True); os.makedirs(W)
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', SAVEGATE_JOURNAL=W + '.jr', SAVEGATE_CACHE=W + '.ca'); os.environ.pop('RVTBALLET_PRE2024_OPS', None)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
from rvtballet import save, edit
f = glob.glob(os.path.expanduser('~/rvt-research/corpus/%s/%s' % (y, pat)))[0]; src = W + '/m' + os.path.splitext(f)[1]; shutil.copy(f, src)
h0 = hashlib.sha256(open(src, 'rb').read()).hexdigest()
import rvt_params
P0 = rvt_params.params(src); E = next(e for e, x in sorted(P0.items()) if (x.get('params', x) if isinstance(x, dict) else {}).get('Comments') == '')
os.link(src, W + '/hard' + os.path.splitext(f)[1]); os.symlink(src, W + '/sym' + os.path.splitext(f)[1])
dests = [('same path', src), ('hard link', W + '/hard' + os.path.splitext(f)[1]), ('symlink', W + '/sym' + os.path.splitext(f)[1]), ('dot alias', W + '/./m' + os.path.splitext(f)[1])]
listing0 = sorted(os.listdir(W)); ok = 0
for name, d in dests:
    ss = save.SaveSessions()
    try:
        save.add_edit(ss, 'm', src, edit.validate_op({'op': 'set_string', 'eid': E, 'param': 'Comments', 'value': 'selfover'}))
        save.save_as(ss, 'm', src, d); res = 'SAVED (BAD)'
    except Exception as x: res = 'REFUSED %s: %s' % (type(x).__name__, str(x)[:90])
    finally: [q.close() for q in ss.docs.values()]
    same = hashlib.sha256(open(src, 'rb').read()).hexdigest() == h0; lst = sorted(os.listdir(W)) == listing0
    good = res.startswith('REFUSED') and same and lst; ok += good
    print(y, name, res, 'source identical' if same else 'SOURCE CHANGED', 'dir unchanged' if lst else 'DIR CHANGED %s' % sorted(set(os.listdir(W)) ^ set(listing0)), 'OK' if good else 'FAIL', flush=True)
print(y, 'RESULT', ok, '/', len(dests))
