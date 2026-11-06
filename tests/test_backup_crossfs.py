"""backup store on a DIFFERENT file system than the document (real tmpfs through rootless unshare): SAVE! works, the backup is a verified copy (no rename/link across devices), restore is byte-identical. Skipped when unshare is unavailable. Synthetic."""
import os, sys, shutil, subprocess, textwrap, pytest
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')

CODE = textwrap.dedent('''
    import os, sys
    sys.path.insert(0, %r)
    import savegate as sg
    from savegate.adapters import RawAdapter
    base = sys.argv[1]; doc = os.path.join(base, 'disk'); os.makedirs(doc)
    store = os.path.join(base, 'tmpfsmnt'); os.makedirs(store)
    os.system('mount -t tmpfs -o size=8m tmpfs ' + store)
    assert os.stat(store).st_dev != os.stat(doc).st_dev, 'not a different device'
    os.environ['SAVEGATE_CACHE'] = store + '/c'; os.environ['SAVEGATE_JOURNAL'] = store + '/j'; os.environ['SAVEGATE_BACKUPS'] = 'cache'
    f = os.path.join(doc, 'a.bin'); open(f, 'wb').write(b'orig' * 1000)
    with sg.open_doc(f, RawAdapter(), sg.Config(allow_overwrite=True, require_gate=False)) as d: sg.save(d, b'new', {'modified': ['file']})
    assert open(f, 'rb').read() == b'new'
    bs = sg.list_backups(f); assert bs, 'no backup'
    assert open(bs[0][1], 'rb').read() == b'orig' * 1000
    assert os.stat(bs[0][1]).st_dev != os.stat(f).st_dev
    assert [n for n in os.listdir(doc)] == ['a.bin'], os.listdir(doc)
    print('CROSSFS OK')
''' % ROOT)

def test_crossfs(tmp_path):
    if not sys.platform.startswith('linux') or not shutil.which('unshare'): pytest.skip('needs Linux unshare')
    r = subprocess.run(['unshare', '-rm', sys.executable, '-c', CODE, str(tmp_path)], capture_output=True, text=True)
    if 'CROSSFS OK' not in r.stdout:
        if 'mount' in r.stderr.lower() and 'Traceback' not in r.stderr or r.returncode in (1, 126, 127) and 'unshare' in r.stderr: pytest.skip('unshare/mount unavailable: ' + r.stderr[-120:])
        pytest.fail(r.stdout[-300:] + r.stderr[-600:])
