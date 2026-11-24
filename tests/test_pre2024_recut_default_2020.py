"""c7x-opusyears 2026-11-24: Revit 2020 member re-cuts are allowed by DEFAULT (save.PRE2024_RECUT_YEARS = {'2020'}): 3 Autodesk 2020 files
(rst_basic, Commercial, Residential) have VM-green re-cut outputs (j68A/j68D, 6/6 PASS). The same 4000-char Comments that re-cuts members on
the Autodesk 2020 rst_basic sample (element 23, as judged) saves through the default SAVE AS with exact readback and an untouched source;
a 2022 file keeps the refusal (no third VM-green file yet). Fails without the table entry (LayoutChanged)."""
import os, sys, glob, tempfile, shutil, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
T = tempfile.mkdtemp(prefix='rc20_')
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c')
for k in ('RVTBALLET_PRE2024_OPS', 'RVTBALLET_ALLOW_OVERWRITE', 'RVTBALLET_PRE2024_RECUT'): os.environ.pop(k, None)
import pytest
F = sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/2020/*rst_basic_sample_project.rvt')))
LONG = ''.join('Long comment %04d. ' % i for i in range(211))[:4000]
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()


@pytest.mark.skipif(not F, reason='Autodesk 2020 rst_basic sample absent')
def test_2020_recut_default_saves():
    import rvt_params
    from rvtballet import save, edit
    assert '2020' in save.PRE2024_RECUT_YEARS and not ({'2021', '2022', '2023'} & save.PRE2024_RECUT_YEARS)
    src = T + '/s.rvt'; shutil.copy(F[0], src); h0 = sha(src); out = T + '/o.rvt'; ss = save.SaveSessions()
    try:
        save.add_edit(ss, 'm', src, edit.validate_op({'op': 'set_string', 'eid': 23, 'param': 'Comments', 'value': LONG}))
        rc = save.member_recuts(ss.doc('m', src).buf, save._pending(ss, 'm', ss.doc('m', src), None, None)[0])
        assert rc, 'this value must re-cut members (otherwise the test proves nothing)'
        save.save_as(ss, 'm', src, out)
    finally: [x.close() for x in ss.docs.values()]
    g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})
    assert sha(src) == h0 and g(rvt_params.params(out).get(23)).get('Comments') == LONG
