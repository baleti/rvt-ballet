"""c1x-rvtsave 209 (2026-11-28): in-place SAVE! (overwrite, gate open) of a file whose BasicFileInfo says Central is refused for each
supported year (2024, 2025, 2026), with the source byte-identical. Autodesk HVAC samples, BasicFileInfo byte-patched to Central (same length)."""
import os, sys, glob, tempfile, hashlib, shutil, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
T = tempfile.mkdtemp(prefix='wsy_')
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c', RVT_CORE_NOCACHE='1', RVTBALLET_ALLOW_OVERWRITE='1')
json.dump({'rvt': {'2024': 'open', '2025': 'open', '2026': 'open'}}, open(T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = T + '/gate.json'
import pytest
OLD = 'Not enabled'.encode('utf-16le')
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()


@pytest.mark.parametrize('year', [2024, 2025, 2026])
def test_inplace_workshared_refused(year):
    F = sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/%d/*Snowdon_Towers_Sample_HVAC.rvt' % year)))
    if not F: pytest.skip('sample absent')
    import rvt_params
    from rvtballet import save, edit
    b = open(F[0], 'rb').read()
    if b.count(OLD) != 1: pytest.skip('BasicFileInfo marker count %d' % b.count(OLD))
    src = T + '/m%d.rvt' % year; open(src, 'wb').write(b.replace(OLD, 'Central    '.encode('utf-16le'))); del b; h0 = sha(src)
    P0 = rvt_params.params(src); g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})
    E = next(e for e, x in sorted(P0.items()) if g(x).get('Comments') == ''); del P0
    ss = save.SaveSessions()
    try:
        save.add_edit(ss, 'm', src, edit.validate_op({'op': 'set_string', 'eid': E, 'param': 'Comments', 'value': 'ws'}))
        with pytest.raises(Exception) as ex: save.save_overwrite(ss, 'm', src)
    finally: [d.close() for d in ss.docs.values()]
    assert 'orkshared' in str(ex.value) or 'workshared' in type(ex.value).__name__.lower() or 'central' in str(ex.value).lower(), (type(ex.value).__name__, str(ex.value))
    assert sha(src) == h0
    assert not glob.glob(src + '.*tmp*')
