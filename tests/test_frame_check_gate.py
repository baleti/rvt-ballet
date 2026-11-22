"""Frame-layer save gate (save._frame_check): a Partitions member frame whose X1 (records starting in the member) disagrees with the payload makes Revit reject the file
(e25c 2025, cp 2024) or silently drop elements (chained ADD, rst_basic 2023). The gate must refuse an output with ONE such stale frame, accept the unchanged file and
an output whose changed stream keeps consistent frames, and only be bypassed with RVTBALLET_FRAME_CHECK=0. Autodesk samples (local corpus), synthetic one-field damage."""
import os, sys, glob, tempfile, struct
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; T = tempfile.mkdtemp()
os.environ['SAVEGATE_JOURNAL'] = T + '/j'; os.environ['SAVEGATE_CACHE'] = T + '/c'
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..'), os.path.join(HERE, '..', 'tools')]
WL = os.path.expanduser('~/rvt-research/write-lab'); sys.path.insert(0, WL); os.environ.setdefault('EXACT', '1'); os.environ.setdefault('KEEPREST', '1')
from rvtballet import save
import wledit, cfb, rvt_frames_regen as R

n = 0
for pat in ('2021/*Construction-DefaultMetric.rte', '2024/*Construction*.rte', '2020/18_rst_basic*.rvt'):
    fs = sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/' + pat)))
    if not fs: continue
    src = fs[0]; a = open(src, 'rb').read()
    ed = wledit.Editor(src); S = cfb.CFB(a).streams(); W = R.id_width(S)
    pn = next(p for p in sorted(S) if p.startswith('Partitions/') and ed.part(p).n > 3)
    pt = ed.part(pn); k = next(k for k, m in sorted(R.regen(pt, W).items()) if m[0] == 4)      # a whole-record member (X1 of a last piece is not enforced by Revit)
    g = pt.gaps[k]; u = struct.unpack_from('<8I', bytes(g))
    struct.pack_into('<I', g, 12, u[3] + 1)      # X1 + 1 on that frame: the single stale field
    dst = T + '/bad' + os.path.splitext(src)[1]; os.environ['WL_NOFRAMEGEN'] = '1'; ed.save(dst); del os.environ['WL_NOFRAMEGEN']; b = open(dst, 'rb').read()      # framegen would repair the frame: off for the damaged copy only
    assert R.stream_mismatches(pn, bytes(cfb.CFB(b).streams()[pn].data), W), 'damage not visible to the model'
    os.environ['RVTBALLET_FRAME_CHECK'] = '1'
    save._frame_check(a, a)      # unchanged: accepted
    try: save._frame_check(a, b); refused = False
    except save.OutputUnreadable as ex: refused = 'frame-layer check' in str(ex)
    assert refused, (src, 'stale X1 frame was accepted')
    struct.pack_into('<I', g, 12, u[3]); ok = T + '/ok' + os.path.splitext(src)[1]; ed.save(ok)
    save._frame_check(a, open(ok, 'rb').read())      # re-saved with the true frame: accepted
    os.environ['RVTBALLET_FRAME_CHECK'] = '0'; save._frame_check(a, b)      # opt-out is the only bypass
    os.environ['RVTBALLET_FRAME_CHECK'] = '1'
    n += 1; print('ok', os.path.basename(src), pn)
assert n, 'no Autodesk sample found'
print('PASS test_frame_check_gate (%d files)' % n)
