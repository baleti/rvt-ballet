"""c6x-rvtwrite item 2: EXPERIMENTAL Level ADD on an existing Revit-saved 2024 project via write-lab machinery + seed-independent Latest patch. usage: rvt_add_level_gen.py BASE OUT NAME ELEV_FT [TEMPLATE_LEVEL_ID]. Needs ~/rvt-research/write-lab. Output must be judged in the Revit VM; never use on originals in place."""
import sys, os, struct
def _refuse_hook(t, v, tb):      # unexpected failure (unknown layout, unreadable file) is a plain refusal, never a traceback; atomic_commit writes nothing before success
    if issubclass(t, (KeyboardInterrupt, SystemExit)): return sys.__excepthook__(t, v, tb)
    sys.stderr.write('REFUSED: input could not be read or edited safely (%s: %s); nothing written\n' % (t.__name__, str(v)[:120])); sys.exit(2)
sys.excepthook = _refuse_hook
WL = os.path.expanduser('~/rvt-research/write-lab'); sys.path[:0] = [WL, os.path.expanduser('~/rvt-research'), os.path.dirname(os.path.abspath(__file__))]; os.environ['RVT_GEOM'] = '1'
import rvtgen, genlib, rvt_geometry as G, rvt_level_latest_patch as P
base, out, name, z = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
import rvt_layout_guard as _lg0; _lg0.require_year(base, ('2024', '2025', '2026'), 'level ADD')
import rvt_name_guard; rvt_name_guard.require_free(base, 'levels', name)
ix = G.file_geometry_index(base); lv = sorted(e for e, v in ix.items() if str(v) == 'Level')
tid = int(sys.argv[5]) if len(sys.argv) > 5 else lv[len(lv) // 2]
g = rvtgen.Gen(base); _pn = None
try: TL = g.template(tid)
except ValueError:      # c4x-opusadds 2026-11-24: vendor (never Revit-resaved) Snowdon 2025 keeps every Level in Partitions/24 while Gen opens /22:
    # insert into the template's own (newest) partition and take that partition's newest ElemTable triple (rvtgen.best_triple, fp25 rule). VM b23.
    _pn = sorted({h[0] for h in g.e.m.find(tid)})[-1]; g = rvtgen.Gen(base, part=_pn); TL = g.template(tid)
g.itag = TL['item'][8 + 8:8 + 10]
if _pn is None:
    et = g._et(); n = struct.unpack_from('<I', et, 2)[0]
    best = max(range(n), key=lambda k: (struct.unpack_from('<I', et, 6 + 40 * k + 12)[0], struct.unpack_from('<I', et, 6 + 40 * k + 8)[0]))
    ea, eb, _ = struct.unpack_from('<3I', et, 6 + 40 * best + 8)
else:
    ea, eb, _ = g.best_triple(own_partition=True, by_created=True); print('template partition', _pn, 'own-partition triple', (ea, eb))
    # c4x-opusadds 2026-11-24: the new row takes the partition's newest CREATION episode (f0==f1); a pick whose f0 and f1 differ was dropped by Revit 2026 (b35)
    if ea != eb: raise SystemExit('REFUSED: newest creation row of %s has f0 %d != f1 %d (layout not VM-proven); nothing written' % (_pn, ea, eb))
tr = (ea, eb, eb)
nid = g.nextid; g.nextid += 1
hd, rec, it, row = genlib.make_level(g, TL, nid, name, z, tr); g.new.append((hd, rec, it, nid)); g.rows.append(row)
def _names():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); import rvtballet.fastquery as FQ
    return [x['name'] for x in FQ.levels_grids(base)['levels']]
def _lp(raw):
    nm = _names()
    try: return P.patch(raw, lv, nid, names=nm)[0]
    except AssertionError:
        try: return P.patch_v2(raw, lv, nid, names=nm)[0]
        except AssertionError as e: sys.exit('REFUSED: the Latest level registries of this file do not match the known layout (%s); nothing written' % (e,))
g.latest_edits = [('Latest', _lp)]
g.edits = []
import rvt_layout_guard; rvt_layout_guard.atomic_commit(g, out, base); print('wrote', out, 'new level id', nid, 'template', tid, 'levels before', len(lv))
