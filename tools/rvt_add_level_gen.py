"""c6x-rvtwrite item 2: EXPERIMENTAL Level ADD on an existing Revit-saved 2024 project via write-lab machinery + seed-independent Latest patch. usage: rvt_add_level_gen.py BASE OUT NAME ELEV_FT [TEMPLATE_LEVEL_ID]. Needs ~/rvt-research/write-lab. Output must be judged in the Revit VM; never use on originals in place."""
import sys, os, struct
def _refuse_hook(t, v, tb):      # unexpected failure (unknown layout, unreadable file) is a plain refusal, never a traceback; atomic_commit writes nothing before success
    if issubclass(t, (KeyboardInterrupt, SystemExit)): return sys.__excepthook__(t, v, tb)
    sys.stderr.write('REFUSED: input could not be read or edited safely (%s: %s); nothing written\n' % (t.__name__, str(v)[:120])); sys.exit(2)
sys.excepthook = _refuse_hook
WL = os.path.expanduser('~/rvt-research/write-lab'); sys.path[:0] = [WL, os.path.expanduser('~/rvt-research'), os.path.dirname(os.path.abspath(__file__))]; os.environ['RVT_GEOM'] = '1'
import rvtgen, genlib, rvt_geometry as G, rvt_level_latest_patch as P
base, out, name, z = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
import math as _m      # c4x-opusadds 2026-11-30 (queue 123): NaN/inf/far values were parsed with float() and used unchecked (NaN also passes 'abs(a - b) > tol' tests)
if not all(_m.isfinite(v) and abs(v) <= 105600 for v in (z,)): raise SystemExit('REFUSED: level elevation must be finite and within 20 miles (105600 ft) of the origin; nothing written')
import rvt_layout_guard as _lg0; _lg0.require_year(base, ('2024', '2025', '2026'), 'level ADD')
import rvt_name_guard; rvt_name_guard.require_free(base, 'levels', name)
ix = G.file_geometry_index(base); lv = sorted(e for e, v in ix.items() if str(v) == 'Level')
def _project_levels():      # c4x-opusadds 2026-11-24: Snowdon Site keeps family-owned Levels in the Level list; the default template must be a PROJECT level
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); import rvtballet.fastquery as FQ
    return sorted(x['id'] for x in FQ.levels_grids(base)['levels'])
_pl = [e for e in lv if e in set(_project_levels())]
if len(sys.argv) <= 5 and not _pl: raise SystemExit('REFUSED: no project-owned Level to use as template; nothing written')
tid = int(sys.argv[5]) if len(sys.argv) > 5 else _pl[len(_pl) // 2]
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
    if str(_lg0.year_of(base)) == '2026' and ea != eb:
        # c4x-opusadds 2026-11-24 (VM b45): Revit 2026 silently dropped the new level on vendor Snowdon Site 2026 with the (f1,f0) pick (1018,1080,1080)
        # in its partition /100 (newest creation episode 1079), the same drop as Electrical 2026 (b35, f0 != f1). Picks with f0 == f1 stay as they were
        # (2026 HVAC/Plumbing/Facades VM PASS, Facades from another partition); 2024/2025 keep f0 != f1 rows (VM PASS). So only a 2026 f0 != f1 pick
        # moves to the partition's newest CREATION episode, refused when that row also has f0 != f1
        ea, eb, _ = g.best_triple(own_partition=True, by_created=True); print('2026: partition', g.pn, 'creation-episode triple', (ea, eb))
        if ea != eb: raise SystemExit('REFUSED: newest creation row of %s has f0 %d != f1 %d (layout not VM-proven on 2026); nothing written' % (g.pn, ea, eb))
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
        except AssertionError as e:
            # c4x-opusadds 2026-11-24 (Revit 2025 Snowdon Site witness, byte-equal): registry counts n, n-2, n-1, n-1, 4 extra first-level-id hits
            # after C, and the name counter 'L3' whose prefix only matches a Level owned by a family ('Level 1'); last fallback, strict grammars first
            # byte-equal to Revit's own level add on Snowdon Site 2024 (wit24site), 2025 and 2026, so the year gate above (2024-2026) covers it
            P._WIDE = True
            try:
                import rvtballet.fastquery as FQ
                return P.patch_v2(raw, lv, nid, names=sorted({x['name'] for x in FQ.collect(base, cls='Level')}))[0]
            except AssertionError as e2: sys.exit('REFUSED: the Latest level registries of this file do not match the known layout (%s / %s); nothing written' % (e, e2))
            finally: P._WIDE = False
g.latest_edits = [('Latest', _lp)]
g.edits = []
import rvt_layout_guard; rvt_layout_guard.atomic_commit(g, out, base); print('wrote', out, 'new level id', nid, 'template', tid, 'levels before', len(lv))
