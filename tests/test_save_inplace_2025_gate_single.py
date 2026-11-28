"""c1x-rvtsave 212 (2026-11-28): lightweight single-file pin of the 2025 gate: in-place SAVE! (overwrite env on, gate has 2024/2026 open, 2025 NOT open) of the smallest 2025 Autodesk sample
is refused and the source stays byte-identical with no temp leftovers. (test_2025_gate_refusal.py loops over every 2025 file and is too heavy for a loaded host.)"""
import os, sys, glob, tempfile, hashlib, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
T = tempfile.mkdtemp(prefix='g25_')
os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c', RVT_CORE_NOCACHE='1', RVTBALLET_ALLOW_OVERWRITE='1')
json.dump({'rvt': {'2024': 'open', '2026': 'open'}}, open(T + '/gate.json', 'w')); os.environ['SAVEGATE_GATE'] = T + '/gate.json'
import pytest, shutil
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()


def test_inplace_2025_closed_gate_refused():
    F = sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/2025/*Snowdon_Towers_Sample_HVAC.rvt')))
    if not F: pytest.skip('sample absent')
    import rvt_params
    from rvtballet import save, edit
    src = T + '/m25.rvt'; shutil.copy(F[0], src); h0 = sha(src)
    P0 = rvt_params.params(src); g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})
    E = next(e for e, x in sorted(P0.items()) if g(x).get('Comments') == ''); del P0
    ss = save.SaveSessions()
    try:
        save.add_edit(ss, 'm', src, edit.validate_op({'op': 'set_string', 'eid': E, 'param': 'Comments', 'value': 'g25'}))
        with pytest.raises(Exception) as ex: save.save_overwrite(ss, 'm', src)
    finally: [d.close() for d in ss.docs.values()]
    print(type(ex.value).__name__, str(ex.value)[:200])
    assert sha(src) == h0 and not glob.glob(src + '.*tmp*')
