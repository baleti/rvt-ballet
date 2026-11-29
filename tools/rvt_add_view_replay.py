"""c6x-rvtwrite item 7: EXPERIMENTAL plan-view ADD by REPLAY of a Revit-made witness (same-layout base only). usage: rvt_add_view_replay.py BASE TEMPLATE_FILE TEMPLATE_FIRST COUNT DIFF_JSON OUT
BASE = a Revit-saved 2024 file that already holds the level the template view references (e.g. rvt_add_level_gen.py output, new level id == TEMPLATE_FIRST-1); TEMPLATE_FILE = the Revit-made file with the view (records TEMPLATE_FIRST..+COUNT-1 = DBViewPlan, ExtentElem, Viewer, ...);
DIFF_JSON = rvt_diff.py --json of (witness with level only, witness with level+view): its Global/Latest runs are replayed byte-exact with the old bytes asserted, so any layout difference refuses with nothing written. Not general, no Revit verdict by itself: judge the output in the Revit VM. Autodesk samples / synthetic only."""
import sys, os, struct, json
WL = os.path.expanduser('~/rvt-research/write-lab'); sys.path[:0] = [WL, os.path.expanduser('~/rvt-research'), os.path.dirname(os.path.abspath(__file__))]; os.environ['RVT_GEOM'] = '1'
import rvtgen, genlib
from genlib2 import setphase, restamp
base, tf, first, cnt, dj, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5], sys.argv[6]
import rvt_layout_guard as _lg0; _lg0.require_year(base, ('2024',), 'view ADD replay'); _lg0.same_year(base, tf)
runs = json.load(open(dj))['globals']['Global/Latest']['runs']
W = 8; tids = list(range(first, first + cnt)); G2 = rvtgen.Gen(tf); g = rvtgen.Gen(base); T0 = G2.template(first); g.itag = T0['item'][8 + 8:8 + 10]
et = g._et(); n = struct.unpack_from('<I', et, 2)[0]
best = max(range(n), key=lambda k: (struct.unpack_from('<I', et, 6 + 40 * k + 12)[0], struct.unpack_from('<I', et, 6 + 40 * k + 8)[0]))
ea, eb, _ = struct.unpack_from('<3I', et, 6 + 40 * best + 8); tr = (ea, eb, eb)
if g.nextid != first: sys.exit('REFUSED: base next id %d != template first id %d (replay needs the same id range); nothing written' % (g.nextid, first))
import rvt_layout_guard as _lgp; _pr = _lgp.phase_swap_refusal([G2.template(t)[k] for t in tids for k in ('hdr', 'rec', 'item')], lambda i: (g.template(i)['cls'] if i in g.e.m.ids else None), W=W)
if _pr: raise SystemExit(_pr)      # c4x-opusadds 2026-11-29 (queue 60): setphase below would rewrite a foreign id 7019
g.nextid += cnt
for t in tids:
    T = G2.template(t); hdr = bytearray(T['hdr']); rec = bytearray(g.stamp(bytes(T['rec']))); item = bytearray(T['item'])
    setphase(hdr); setphase(rec); rec = g.stamp(bytes(rec)); setphase(item); item = restamp(bytes(item), W)
    g.new.append((bytes(hdr), bytes(rec), bytes(item), t)); g.rows.append(genlib._row(g, T, t, 8, tr))
import adiff; _TL = adiff.graw(tf, 'Global/Latest')      # the json truncates long runs: take the NEW bytes from the Revit-made file itself
def _latest(raw):
    raw = bytearray(raw)
    for r in sorted(runs, key=lambda r: -r['old_off']):
        old = bytes.fromhex(r['old']); o = r['old_off']; new = bytes(_TL[r['new_off']:r['new_off'] + r['new_len']])
        if bytes(raw[o:o + len(old)]) != old: sys.exit('REFUSED: Global/Latest at %d differs from the witness base (layout mismatch); nothing written' % o)
        raw[o:o + len(old)] = new
    return bytes(raw)
g.latest_edits = [('Latest', _latest)]; g.edits = []
print('records staged', tids)
import rvt_layout_guard; rvt_layout_guard.atomic_commit(g, out, base); print('wrote', out)
