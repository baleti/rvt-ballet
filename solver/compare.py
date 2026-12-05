"""solver.compare (lane core): container-level, field-level comparison of two saves of one document. Read-only.
python3 -m solver.compare A.rvt B.rvt [--json OUT]
Reports, per layer of the save: stream set (added/removed/renamed partitions), Global/* + plain streams (equal / changed with byte runs),
ElemTable rows (added, removed, changed per column a/f1/f2 with the value transition), records per element (same bytes / body changed /
moved layer / A-link only), ElementHeaders likewise.  Used to score the planner against Revit's own save (identity = every class 'same').
"""
import sys, json, difflib
from collections import Counter
from .container import Container


def byte_runs(a, b, maxruns=12):
    if a == b: return []
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False) if max(len(a), len(b)) < 200000 else None
    if sm is None: return [('size', len(a), len(b))]
    out = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op != 'equal': out.append((op, i1, a[i1:i2][:48].hex(), j1, b[j1:j2][:48].hex()))
        if len(out) >= maxruns: break
    return out


def rec_key(r):
    """record identity without the A word (A = link to the previous record, changes with the neighbour; derived by the frame/chain rule)"""
    return r.raw[4:]


def compare(pa, pb, records=True):
    A, B = (pa if isinstance(pa, Container) else Container(pa)), (pb if isinstance(pb, Container) else Container(pb))
    rep = {'year': [A.year(), B.year()], 'layers': [A.layers(), B.layers()]}
    na, nb = set(A.names()), set(B.names())
    rep['streams_added'] = sorted(nb - na); rep['streams_removed'] = sorted(na - nb)
    g = {}
    for n in sorted(na & nb):
        if n.startswith('Partitions/'): continue
        if A.raw[n] == B.raw[n]: continue
        ia, ib = A.inflated(n), B.inflated(n)
        if ia is not None and ib is not None:
            g[n] = {'stored_only': ia == ib, 'len': [len(ia), len(ib)], 'runs': byte_runs(ia, ib)}
        else:
            g[n] = {'plain': True, 'len': [len(A.raw[n]), len(B.raw[n])], 'runs': byte_runs(A.raw[n], B.raw[n])}
    rep['streams_changed'] = g
    ra, rb = A.rows(), B.rows()
    rep['rows_added'] = sorted(set(rb) - set(ra)); rep['rows_removed'] = sorted(set(ra) - set(rb))
    tr = Counter(); chg = {}
    for i in set(ra) & set(rb):
        x, y = ra[i], rb[i]
        if x.raw == y.raw: continue
        t = tuple((c, getattr(x, c), getattr(y, c)) for c in ('a', 'f1', 'f2') if getattr(x, c) != getattr(y, c))
        if x.raw[:4] == y.raw[:4] and not t: t = (('other', x.raw.hex(), y.raw.hex()),)
        tr[tuple((c, u, v) for c, u, v in t)] += 1; chg[i] = t
    rep['rows_changed'] = {'n': len(chg), 'transitions': [(list(k), v) for k, v in tr.most_common(40)], 'ids': sorted(chg)[:200]}
    rep['et_trailer'] = [A.elemtable()[4].hex(), B.elemtable()[4].hex()] if A.elemtable()[4] != B.elemtable()[4] else None
    if records:
        RA, RB = A.records(), B.records(); cls = Counter(); body = []; moved = Counter()
        for i in set(RA) | set(RB):
            a, b = RA.get(i, []), RB.get(i, [])
            ka, kb = [rec_key(r) for r in a], [rec_key(r) for r in b]
            if not a: cls['new_id'] += 1; continue
            if not b: cls['gone_id'] += 1; continue
            # B's newest version(s) vs A's newest
            if ka[-1] == kb[-1] and len(set(kb) - set(ka)) == 0: c = 'same'
            elif set(kb) - set(ka): c = 'new_version'; body.append(i)
            else: c = 'dropped_version'
            cls[c] += 1
            moved[(a[-1].layer, b[-1].layer)] += 1
        rep['records'] = {'classes': dict(cls), 'new_version_ids': sorted(body)[:200], 'newest_layer_moves': [(list(k), v) for k, v in moved.most_common()]}
        HA, HB = A.headers(), B.headers(); hc = Counter(); hid = []
        for i in set(HA) | set(HB):
            a, b = [h.raw for h in HA.get(i, [])], [h.raw for h in HB.get(i, [])]
            if a == b: hc['same'] += 1
            else: hc['changed'] += 1; hid.append(i)
        rep['headers'] = {'classes': dict(hc), 'changed_ids': sorted(hid)[:200]}
    return rep


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('a'); ap.add_argument('b'); ap.add_argument('--json'); ap.add_argument('--no-records', action='store_true')
    o = ap.parse_args(argv)
    r = compare(o.a, o.b, records=not o.no_records)
    s = json.dumps(r, indent=1, default=str)
    if o.json: open(o.json, 'w').write(s)
    print(s[:20000])


if __name__ == '__main__':
    main(sys.argv[1:])
