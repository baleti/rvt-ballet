"""segedit.save_in_place (segment-writer SAVE!, used by tools/rvt_suite.py) checks only the savegate gate file. With a wildcard gate {"rvt": {"*": "open"}}
it must still refuse a Revit 2020-2023 file (4-byte ids; those years write only through save.py's per-op gate), leaving the file byte-identical.
c5x-opusyears 2026-11-22. Autodesk Construction 2021 template (light)."""
import os, sys, glob, json, shutil, tempfile, hashlib
T = tempfile.mkdtemp(); json.dump({'rvt': {'*': 'open'}}, open(T + '/gate.json', 'w'))
os.environ.update(SAVEGATE_GATE=T + '/gate.json', SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c', RVTBALLET_ALLOW_OVERWRITE='1')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import segedit
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()

def main():
    fs = glob.glob(os.path.expanduser('~/rvt-research/corpus/2021/*Construction-DefaultMetric.rte'))
    if not fs: print('skip'); return
    try:
        p = T + '/c21.rte'; shutil.copy(fs[0], p); h0 = sha(p); why = None
        try: segedit.save_in_place(p, [{'op': 'set_string', 'eid': 281147, 'param': 'Comments', 'value': 'segedit-2021'}])
        except Exception as e: why = type(e).__name__ + ' ' + str(e)[:160]
        assert why is not None, 'segedit wrote a Revit 2021 file in place'
        assert sha(p) == h0, ('file changed although refused', why)
        assert os.listdir(T) and not [f for f in os.listdir(T) if f.startswith('c21') and f != 'c21.rte'], os.listdir(T)
        print('PASS refused:', why)
    finally: shutil.rmtree(T, ignore_errors=True)

if __name__ == '__main__': main()
