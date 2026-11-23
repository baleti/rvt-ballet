"""c5x-opusyears: SAVE! of a workshared model short of memory must answer 'workshared' (it can never be overwritten), not TooBig (which tells the user to
close programs and retry). Before the fix check_memory ran first (seen on Revit 2020 rst_basic byte-patched to Central under a 3 GB scope). Autodesk template."""
import os, sys, glob, tempfile, shutil, json
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, HERE)
T = tempfile.mkdtemp(prefix='wsm_'); os.environ.update(SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c', RVTBALLET_EDIT_BACKEND='rvtedit')
from rvtballet import save


def test_workshared_answer_before_toobig():
    fs = sorted(glob.glob(os.path.expanduser('~/rvtfix/corpus/2024/71_*.rte')))
    if not fs: print('skip'); return
    src = T + '/m.rte'; shutil.copy(fs[0], src); gate = T + '/g.json'; json.dump({'rvt': {'2024': 'open'}}, open(gate, 'w'))
    old = 'Not enabled'.encode('utf-16le'); b = open(src, 'rb').read(); open(src, 'wb').write(b.replace(old, 'Central    '.encode('utf-16le')))
    def short(*a, **k): raise save.TooBig('forced: not enough memory')
    cm = save.check_memory; save.check_memory = short
    ss = save.SaveSessions(save._import().Config(allow_overwrite=True, gate_file=gate))
    try:
        try: save.save_overwrite(ss, 'm', src, new_bytes=b); got = None
        except Exception as ex: got = type(ex).__name__
        assert got == 'Workshared', got
        assert open(src, 'rb').read() == b.replace(old, 'Central    '.encode('utf-16le'))
        print('PASS workshared before memory')
    finally:
        save.check_memory = cm; [d.close() for d in ss.docs.values()]; shutil.rmtree(T, ignore_errors=True)


if __name__ == '__main__': test_workshared_answer_before_toobig()
