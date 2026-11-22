"""A file whose size alone exceeds the memory budget is refused (TooBig, 507) BEFORE the document is opened, for SAVE! and SAVE AS; the source stays byte-identical. Synthetic 2024 .rte with a tiny RVTPLAT_MEM_GB; the document open is monkeypatched to fail the test if reached."""
import os, sys, shutil, hashlib, tempfile, json
T = tempfile.mkdtemp(); os.environ['SAVEGATE_JOURNAL'] = T + '/j'; os.environ['SAVEGATE_CACHE'] = T + '/c'; os.environ['RVTBALLET_SNAPSHOT_CACHE'] = T + '/snap'; os.environ['RVTBALLET_ALLOW_OVERWRITE'] = '1'
os.environ['RVTPLAT_MEM_GB'] = '0.01'; json.dump({'rvt': {'2024': 'open'}}, open(T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = T + '/gate.json'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import save
S = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte')
if not os.path.exists(S) or not save.SaveSessions().available: print('skip'); sys.exit(0)
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
p = T + '/m.rte'; shutil.copy(S, p); h0 = sha(p); ss = save.SaveSessions()
def boom(*a, **k): raise AssertionError('document opened before the memory guard')
ss.doc = boom
for name, fn in (('save', lambda: save.save_overwrite(ss, 'm', p, new_bytes=b'x', manifest={})), ('saveas', lambda: save.save_as(ss, 'm', p, T + '/o.rte', new_bytes=b'x', manifest={}))):
    try: fn(); raise SystemExit(name + ' accepted')
    except save.TooBig as e: print(name, 'refused TooBig before open:', str(e)[:70])
assert sha(p) == h0 and not os.path.exists(T + '/o.rte'); shutil.rmtree(T); print('ok')
