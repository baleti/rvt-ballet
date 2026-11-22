"""SAVE AS must keep the source's Revit extension (case aside): Revit decides project / template / family by the extension and rejects a mislabeled
copy ("not a valid .rvt file"; the CLI already refused any change, judge history has wrong-extension open failures). Found by c5x-opusyears 2026-11-22:
the DEFAULT path (save.save_as, Revit 2022 Construction template, Comments) wrote the template's bytes as out.rvt, out.rfa and an extension-less file,
and the UI's check_dest only refused a project<->family change (template .rte -> project .rvt passed). Checks: refused with nothing written for .rvt/.rfa/'',
a case-only change (.RTE) is still saved, check_dest refuses .rte -> .rvt. Fails without the fix. Autodesk template only."""
import os, sys, glob, tempfile, shutil, hashlib
T = tempfile.mkdtemp(); os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c'); os.environ.pop('RVTBALLET_PRE2024_OPS', None)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
from rvtballet import save, edit


def test_saveas_extension_kept():
    f = glob.glob(os.path.expanduser('~/rvt-research/corpus/2022/*Construction-DefaultMetric.rte'))
    if not f: print('skip'); return
    try:
        src = T + '/s.rte'; shutil.copy(f[0], src); h0 = hashlib.sha256(open(src, 'rb').read()).hexdigest()
        for dext, want in (('.rvt', False), ('.rfa', False), ('', False), ('.RTE', True)):
            dest = T + '/out' + dext; ss = save.SaveSessions()
            try: save.add_edit(ss, 'm', src, edit.validate_op({'op': 'set_string', 'eid': 24, 'param': 'Comments', 'value': 'x'})); save.save_as(ss, 'm', src, dest); ok = True; why = ''
            except Exception as e: ok = False; why = type(e).__name__ + ' ' + str(e)[:80]
            for d in ss.docs.values(): d.close()
            print(' .rte ->', repr(dext), 'saved' if ok else 'refused: ' + why)
            assert ok == want, (dext, ok, why)
            if not want: assert not os.path.exists(dest), (dext, 'output left')
            elif os.path.exists(dest): os.remove(dest)
        assert hashlib.sha256(open(src, 'rb').read()).hexdigest() == h0
        try: save.check_dest(T + '/x.rvt', src)
        except save.BadDest as e: print(' check_dest refused .rte -> .rvt:', str(e)[:70])
        else: raise AssertionError('check_dest accepted .rte -> .rvt')
        print('PASS')
    finally: shutil.rmtree(T, ignore_errors=True)


if __name__ == '__main__': test_saveas_extension_kept()
