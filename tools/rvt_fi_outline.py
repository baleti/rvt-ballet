"""c3x-opusjudge 2026-11-28: offline check that a NEW FamilyInstance carries its own cached extents, not its template's.
Two Revit-VM-proven defect shapes (strict ADD twins, judge1 f8d9848 / 7616ba1), both open clean with the exact Location:
 (a) rvt_add_clone door 975217 (rst_basic 2020/2022): header Outline.m_minmax stayed at the template -> Revit bbox at the template;
 (b) rvt_add_column_gen3 column at (10,10) from a (5,5) template (Revit 2024): header right, but the zone item's cached box pair
     ([min][max][min][max], 48 bytes apart) stayed at (5,5) -> Revit bbox at (5,5).
check(path, ids) returns a list of (id, where, origin, box) for every box that does not contain the instance's Trf origin in plan (x, y)
within `margin` ft. Measured on 22 on-disk ADD outputs: flags exactly the stale builds (4 old door clones, coladd24f, 5 chain_* rows),
passes every strict-VM-PASS output (fixed door clones 2020-2022, coladd24e at the template position)."""
import os, struct, sys

def item_boxes(item, W):
    """(offset, (minx, miny, minz, maxx, maxy, maxz)) of cached box pairs in a zone item: the same 6 doubles twice, 48 bytes apart (rvtedit._shifted)"""
    out = []
    for o in range(W + 8, min(len(item) - 96, 400)):
        a = struct.unpack_from('<6d', item, o)
        if a == struct.unpack_from('<6d', item, o + 48) and all(w == w for w in a) and all(a[k] <= a[k + 3] for k in range(3)) and abs(a[0]) + abs(a[1]) + abs(a[2]) > 0: out.append((o, a))
    return out

def _inside(p, b, m): return all(b[i] - m <= p[i] <= b[i + 3] + m for i in (0, 1))

def check_template(T, W, margin=0.5):
    """issues for one template dict (rvtgen.Gen.template): header outline and zone item boxes vs the Trf origin"""
    if T.get('cls') != 'FamilyInstance': return []
    L = {n: (o, e) for n, o, e, _ in T['log']}; hl = {n: (o, e) for n, o, e, _ in T['hlog']}
    if 'Trf.m_or' not in L or L['Trf.m_or'][1] - L['Trf.m_or'][0] != 24: return []
    p = struct.unpack_from('<3d', T['rec'], L['Trf.m_or'][0]); bad = []
    if 'Outline.m_minmax' in hl:
        b = struct.unpack_from('<6d', T['hdr'], hl['Outline.m_minmax'][0])
        if not _inside(p, b, margin): bad.append(('header', p, b))
    for o, b in item_boxes(T['item'], W):
        if not _inside(p, b, margin): bad.append(('item@%d' % o, p, b))
    return bad

def check(path, ids, margin=0.5):
    sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')]
    os.environ.setdefault('RVT_GEOM', '1')
    import rvtgen
    g = rvtgen.Gen(path); out = []; gens = {}
    def tmpl(i):      # the new element may live in a later partition (ADD built there): try each partition before giving up
        try: return g, g.template(i)
        except (IndexError, ValueError):
            for pn in [x for x in g.e.m.parts if x != getattr(g, 'pn', None)]:
                if pn not in gens:
                    try: gens[pn] = rvtgen.Gen(path, part=pn)
                    except TypeError:      # edit-engine Gen takes the partition from $PART
                        os.environ['PART'] = pn; gens[pn] = rvtgen.Gen(path)
                try: return gens[pn], gens[pn].template(i)
                except (IndexError, ValueError): pass
            raise
    for i in ids:
        gi, T = tmpl(int(i))
        for w, p, b in check_template(T, gi.W, margin): out.append((int(i), w, [round(v, 3) for v in p], [round(v, 3) for v in b]))
    return out

if __name__ == '__main__':
    r = check(sys.argv[1], [int(x) for x in sys.argv[2:]])
    for x in r: print('STALE', *x)
    sys.exit(1 if r else 0)
