"""Revit 2021-2023 (4-byte ids, research per-op gate RVTBALLET_PRE2024_OPS=1): hostile Comments values must be refused through the SAVE path with the
source byte-identical and no output file: non-BMP (emoji, CJK ext B), NUL, an unpaired surrogate, 5000 characters. Measured c5x-opusyears 2026-11-22
(hostprobe on 2020-2023 Autodesk samples: all refused, untouched). Autodesk Construction templates only (~1.3 GB per open, run alone).
python tests/test_pre2024_hostile_values.py   (YEARS=2021,2022,2023 by default)"""
import os, sys, glob, tempfile, shutil, hashlib
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_PRE2024_OPS'] = '1'; T = tempfile.mkdtemp()
os.environ['SAVEGATE_JOURNAL'] = T + '/j'; os.environ['SAVEGATE_CACHE'] = T + '/c'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import save, edit

BAD = (('nonbmp', 'emoji \U0001F600 \U00020000 end'), ('nul', 'nul\x00x'), ('lonesur', 'lone\ud800s'), ('long5000', 'x' * 5000))
EID = 281147      # MaterialElem with an empty Comments in every Construction-DefaultMetric template 2021-2023 (same id the in-place judge cases used)
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()


def main():
    n = 0
    try:
        for y in os.environ.get('YEARS', '2021,2022,2023').split(','):
            fs = glob.glob(os.path.expanduser('~/rvt-research/corpus/%s/*Construction-DefaultMetric.rte' % y))
            if not fs: print('skip', y); continue
            src = T + '/s%s.rte' % y; shutil.copy(fs[0], src); h0 = sha(src)
            for tag, v in BAD:
                ss = save.SaveSessions(); out = T + '/o%s_%s.rte' % (y, tag); why = None
                try:
                    save.add_edit(ss, tag + y, src, edit.validate_op({'op': 'set_string', 'eid': EID, 'param': 'Comments', 'value': v})); save.save_as(ss, tag + y, src, out)
                except Exception as e: why = type(e).__name__ + ' ' + str(e)[:90]
                finally:
                    for d in ss.docs.values(): d.close()
                assert why is not None, (y, tag, 'hostile value was SAVED')
                assert 'TooBig' not in why and 'Memory' not in why, (y, tag, 'refused for the wrong reason (memory), value check not reached', why)
                assert sha(src) == h0 and not os.path.exists(out), (y, tag, 'refusal left a change')
                print(' ', y, tag, 'refused:', why); n += 1
        print('PASS', n)
    finally: shutil.rmtree(T, ignore_errors=True)


if __name__ == '__main__': main()
