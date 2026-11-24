"""c7x-opusyears 2026-11-24: a DEFAULT (no opt-in) Comments SAVE AS of a workshared 2020-2023 file is refused, and the refusal names the real reason
('workshared'), not the generic 'another op, raw bytes, a no-op save or a limited verification' (a real 2023 central file got that text). Source
byte-identical, no output. Autodesk sample with its BasicFileInfo byte-patched to 'Central' (same length), as in test_pre2024_workshared_refusal."""
import os, sys, glob, tempfile, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
T = tempfile.mkdtemp(prefix='wsd_')
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c'); os.environ.pop('RVTBALLET_PRE2024_OPS', None)
import pytest
F = sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/2023/*rst_basic_sample_project.rvt')))
OLD = 'Not enabled'.encode('utf-16le')


@pytest.mark.skipif(not F, reason='Autodesk 2023 rst_basic sample absent')
def test_default_saveas_workshared_names_reason():
    import rvt_params
    from rvtballet import save, edit
    b = open(F[0], 'rb').read(); assert b.count(OLD) == 1
    src = T + '/m.rvt'; open(src, 'wb').write(b.replace(OLD, 'Central    '.encode('utf-16le'))); h0 = hashlib.sha256(open(src, 'rb').read()).hexdigest()
    P0 = rvt_params.params(src); g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})
    E = next(e for e, x in sorted(P0.items()) if g(x).get('Comments') == '')
    ss = save.SaveSessions(); out = T + '/out.rvt'
    try:
        save.add_edit(ss, 'm', src, edit.validate_op({'op': 'set_string', 'eid': E, 'param': 'Comments', 'value': 'ws'}))
        with pytest.raises(Exception) as ex: save.save_as(ss, 'm', src, out)
    finally: [d.close() for d in ss.docs.values()]
    assert type(ex.value).__name__ == 'UnsupportedVersion', repr(ex.value)
    assert 'workshared' in str(ex.value), str(ex.value)
    assert not os.path.exists(out) and hashlib.sha256(open(src, 'rb').read()).hexdigest() == h0
