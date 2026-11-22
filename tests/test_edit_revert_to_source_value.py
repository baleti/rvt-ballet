"""Setting a parameter back to its value in the file must UNDO the pending edit, not be refused while the earlier edit stays queued.
Found by c5x-opusyears 2026-11-22 (default path, Autodesk Construction 2022 template): Comments 'temp' then '' -> the second add_edit was refused
('parameter already has the value'), the 'temp' edit stayed pending, and a following SAVE AS wrote 'temp' although the user had cleared the field.
Checks: after 'temp' then '' no pending op names that element/parameter, another element's edit stays, SAVE AS writes the other edit and the reverted
element keeps its source value. Fails without the fix (refusal at the second add_edit)."""
import os, sys, glob, tempfile, shutil
T = tempfile.mkdtemp(); os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c'); os.environ.pop('RVTBALLET_PRE2024_OPS', None)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
import rvt_params
from rvtballet import save, edit
g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})


def test_revert_to_source_value():
    f = glob.glob(os.path.expanduser('~/rvt-research/corpus/2022/*Construction-DefaultMetric.rte'))
    if not f: print('skip'); return
    try:
        src = T + '/s.rte'; shutil.copy(f[0], src); P0 = rvt_params.params(src); em = [e for e, d in sorted(P0.items()) if g(d).get('Comments') == '']
        A, B = em[0], em[1]; S = lambda e, v: {'op': 'set_string', 'eid': e, 'param': 'Comments', 'value': v}
        ss = save.SaveSessions()
        save.add_edit(ss, 'm', src, S(B, 'kept')); save.add_edit(ss, 'm', src, S(A, 'temp'))
        r = save.add_edit(ss, 'm', src, S(A, ''))      # back to the file's value
        left = [(o['eid'], o.get('value')) for o in ss.edits('m').ops]; print('pending after revert:', left, r.get('reverted'))
        assert all(o['eid'] != A for o in ss.edits('m').ops), left
        assert any(o['eid'] == B for o in ss.edits('m').ops), left
        out = T + '/o.rte'; save.save_as(ss, 'm', src, out)
        for d in ss.docs.values(): d.close()
        P = rvt_params.params(out); print('A', repr(g(P[A]).get('Comments')), 'B', repr(g(P[B]).get('Comments')))
        assert g(P[A]).get('Comments') == '' and g(P[B]).get('Comments') == 'kept'
        print('PASS')
    finally: shutil.rmtree(T, ignore_errors=True)


if __name__ == '__main__': test_revert_to_source_value()
