"""SAVE! in a folder that already holds Revit-style siblings (s.0001.rvt, s.0002.rvt, s.rvt.bak, a lock-like s.rvt.lock text): the siblings must stay byte-identical, the save must succeed or refuse cleanly with the source intact. Synthetic 2024 .rte; skipped when absent."""
import os, sys, tempfile, shutil, hashlib
_T = tempfile.mkdtemp(dir=os.environ.get('TMPDIR')); os.environ['SAVEGATE_JOURNAL'] = _T + '/j'; os.environ['SAVEGATE_CACHE'] = _T + '/c'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
RTE = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte')
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
def main():
    if not os.path.exists(RTE): print('SKIP'); return
    from rvtballet import save
    save._import()
    import savegate as sg
    d = tempfile.mkdtemp(dir=_T); src = d + '/s.rvt'; shutil.copy(RTE, src); h0 = sha(src)
    sib = {}
    for n, data in (('s.0001.rvt', b'old backup one'), ('s.0002.rvt', b'old backup two'), ('s.rvt.bak', b'bak'), ('s.rvt.lock', b'x')):
        open(d + '/' + n, 'wb').write(data); sib[n] = sha(d + '/' + n)
    ss = save.SaveSessions(sg.Config(allow_overwrite=True, require_gate=False)); ss.doc('m', src)
    save.add_edit(ss, 'm', src, {'op': 'set_string', 'eid': 24, 'value': 'Edited by test', 'match': ''})
    try: save.save_overwrite(ss, 'm', src); res = 'accepted'
    except Exception as e: res = 'refused ' + type(e).__name__
    ss.close()
    assert all(sha(d + '/' + n) == h for n, h in sib.items()), 'sibling changed'
    assert res == 'accepted' or sha(src) == h0, 'refused but source changed'
    print('OK', res)
if __name__ == '__main__': main()
