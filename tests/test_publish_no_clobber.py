"""c3x-opusdiag 2026-11-28: product/lab write tools checked 'output exists' only at the start and os.replace()d into the output
name at the end, destroying a file created there during the build. publish_new must never replace such a file."""
import os, re, sys, glob, tempfile, threading, subprocess, pytest
HERE = os.path.dirname(os.path.abspath(__file__)); TOOLS = os.path.join(HERE, '..', 'tools'); sys.path.insert(0, TOOLS)
import rvt_publish as P

def _pair():
    d = tempfile.mkdtemp(); t = os.path.join(d, 't.part'); open(t, 'wb').write(b'new'); return d, t, os.path.join(d, 'o.rvt')

def test_publish_new_creates():
    d, t, o = _pair(); P.publish_new(t, o); assert open(o, 'rb').read() == b'new' and not os.path.exists(t)

def test_publish_new_never_clobbers():
    d, t, o = _pair(); open(o, 'wb').write(b'keep')
    with pytest.raises(P.OutputExists): P.publish_new(t, o)
    assert open(o, 'rb').read() == b'keep' and os.path.exists(t)

def test_publish_new_no_hardlinks_fallback(monkeypatch):
    d, t, o = _pair(); open(o, 'wb').write(b'keep')
    def nolink(*a): raise PermissionError('no links')
    monkeypatch.setattr(os, 'link', nolink)
    with pytest.raises(P.OutputExists): P.publish_new(t, o)
    assert open(o, 'rb').read() == b'keep'
    o2 = os.path.join(d, 'o2.rvt'); P.publish_new(t, o2); assert open(o2, 'rb').read() == b'new'

@pytest.mark.parametrize('tool', ['rvt_dup_owner_type.py', 'rvt_add_clone.py', 'rvt_layout_guard.py', 'rvt_add_link.py'])
def test_tools_publish_without_blind_replace(tool):
    """fails on the old code: each tool's final move into the output name was a bare os.replace"""
    s = open(os.path.join(TOOLS, tool)).read()
    assert 'publish_new(' in s
    assert not re.search(r'os\.replace\((s2, a\.out|a\.out, _final|part, out)\)', s)

H48 = sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/2025/48_*HVAC.rvt')))
@pytest.mark.skipif(not H48 or os.environ.get('RVT_SLOW') != '1', reason='slow (RVT_SLOW=1) or sample absent')
def test_dup_owner_type_race_keeps_file():
    """a file created at OUT while the tool builds (its dupown_ temp dir exists) survives; the tool refuses"""
    d = tempfile.mkdtemp(); o = os.path.join(d, 'o.rvt'); stop = []
    def racer():
        while not stop:
            if glob.glob(os.path.join(d, 'dupown_*')):
                open(o, 'wb').write(b'keep'); return
    th = threading.Thread(target=racer); th.start()
    e = dict(os.environ); e['RVTBALLET_DUP_OWNER_TYPE'] = '1'
    try: r = subprocess.run([sys.executable, os.path.join(TOOLS, 'rvt_dup_owner_type.py'), H48[0], o, '96035', 'X t'], capture_output=True, text=True, env=e)
    finally: stop.append(1); th.join()
    assert open(o, 'rb').read() == b'keep', r.stdout + r.stderr
    assert r.returncode and 'appeared while building' in r.stderr

def test_layout_guard_build_name_unique():
    """fails on the old code: the build name was the fixed out+'.part', removed in the finally clause whatever it was"""
    s = open(os.path.join(TOOLS, 'rvt_layout_guard.py')).read()
    assert "part = out + '.part'" not in s and 'mkstemp(' in s
