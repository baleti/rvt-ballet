"""solver.score_core (lane core): score every rule of solver/rules/core.py against Revit-made base->after pairs.
python3 -m solver.score_core [--dirs ~/c2x-diff] [--out FILE.jsonl] [--jobs N] [--only TAG,...]
A pair = DIR/base.* + DIR/after.* + DIR/BASE_AFTER.json (tools/rvt_diff_vm.py output: Revit opened the sample, saved BASE, made ONE edit, saved AFTER).
Only Autodesk samples / synthetic pairs live there. Output: one JSON row per pair with a verdict per rule (MATCH / MISMATCH / NA + reason).
Prints a summary by rule x year x layout. Read-only."""
import argparse, glob, json, os, sys, traceback
from collections import Counter, defaultdict
from multiprocessing import Pool


def _pair_files(d):
    b = [f for f in glob.glob(os.path.join(d, 'base.*')) if not f.endswith('.json')]
    a = [f for f in glob.glob(os.path.join(d, 'after.*')) if not f.endswith('.json')]
    j = os.path.join(d, 'BASE_AFTER.json')
    return (b[0], a[0], j if os.path.exists(j) else None) if len(b) == 1 and len(a) == 1 else None


def score_pair(d):
    from solver.container import Container
    from solver.rules import core as R
    pf = _pair_files(d)
    if pf is None: return None
    out = {'tag': os.path.basename(d.rstrip('/'))}
    try:
        meta = json.load(open(pf[2])) if pf[2] else {}
        base, after = Container(pf[0]), Container(pf[1])
        out['year'] = base.year(); out['year_after'] = after.year(); out['layers'] = [base.layers(), after.layers()]
        lay = R.layout_of(base, after); out['layout'] = lay
        out['n_added'] = meta.get('n_added'); out['n_removed'] = meta.get('n_removed'); out['n_changed'] = meta.get('n_changed')
        edited = {c['id'] for c in meta.get('changed', [])} | set(meta.get('added', []))
        out['edited_complete'] = len(meta.get('changed', [])) == (meta.get('n_changed') or 0) and len(meta.get('added', [])) == (meta.get('n_added') or 0)
        fr = R.free(base, after); EP = R.ep_of(base); out['EP'] = EP
        # intent label: was a transaction committed? (observable in the witness as a new History episode entry; it is the experiment's label, not a prediction)
        episode = after.inflated('Global/History') != base.inflated('Global/History'); out['episode'] = episode
        v = {}
        p, why = R.pred_history_full(base, fr, {'episode': episode}); v['core.history'] = ('NA', why) if p is None else (('MATCH' if p == after.inflated('Global/History') else 'MISMATCH'), why)
        fr2 = dict(fr); fr2['bfi_guids'] = R.bfi_guids_for(base, fr, episode) if (fr.get('hist_guid') or not episode) else fr['bfi_guids']
        p, why = R.pred_bfi(base, fr2)
        if p is None: v['core.bfi'] = ('NA', why)
        else:
            ok = R.mask_paths(p) == R.mask_paths(after.raw['BasicFileInfo']); v['core.bfi'] = ('MATCH' if ok else 'MISMATCH', why)
        p, why = R.pred_contents_c6(base, fr)
        v['core.contents'] = ('NA', why) if p is None else (('MATCH' if R.contents_view(p) == R.contents_view(after.raw['Contents']) else 'MISMATCH'), why)
        newp = [n for n in after.layers() if n not in base.layers()]
        if lay in ('newlayer',) and len(newp) == 1:
            nelem = int.from_bytes(after.raw[newp[0]][14:18], 'little')
            ed = {'layout': 'newpart', 'nelem': nelem}
        else:
            ed = {'layout': 'same', 'drows': len(after.rows()) - len(base.rows())}
        ed['episode'] = episode
        p, why = R.pred_dit_full(base, fr, ed)
        v['core.dit'] = ('NA', why) if p is None else (('MATCH' if p == after.inflated('Global/DocumentIncrementTable') else 'MISMATCH'), why + ' ' + ed['layout'])
        try:
            p, why = R.pred_projinfo(base, fr); v['core.projinfo'] = ('MATCH' if p == R.projinfo_norm(R.projinfo_xml(after.raw['ProjectInformation'])) else 'MISMATCH', why)
        except Exception as e: v['core.projinfo'] = ('NA', 'projinfo: %s' % e)
        rc = R.classify_rows(base, after, EP, edited)
        bad = rc['bad']; out['rows'] = {k: rc[k] for k in ('ok_same', 'ok_new', 'ok_edit')}; out['rows_bad'] = bad[:60]; out['rows_bad_n'] = len(bad)
        out['rows_bad_kinds'] = dict(Counter(b[1] for b in bad))
        v['core.et_triples'] = ('MATCH' if not bad and not rc['removed'] else 'MISMATCH', 'unexplained rows %d removed %d' % (len(bad), len(rc['removed'])))
        other = sorted(set(n for n in set(base.names()) & set(after.names()) if not n.startswith('Partitions/') and base.raw[n] != after.raw[n])
                       - {'BasicFileInfo', 'Contents', 'Global/DocumentIncrementTable', 'Global/ElemTable', 'Global/History', 'ProjectInformation'})
        out['other_streams_changed'] = other
        out['v'] = v
    except Exception as e:
        out['error'] = '%s: %s' % (type(e).__name__, e); out['tb'] = traceback.format_exc()[-800:]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--dirs', default=os.path.expanduser('~/c2x-diff')); ap.add_argument('--out')
    ap.add_argument('--jobs', type=int, default=4); ap.add_argument('--only'); ap.add_argument('--glob', help='pair dirs glob instead of --dirs/*')
    o = ap.parse_args(argv)
    ds = sorted(d for d in (glob.glob(os.path.expanduser(o.glob)) if o.glob else glob.glob(os.path.join(o.dirs, '*'))) if os.path.isdir(d) and _pair_files(d))
    if o.only: ds = [d for d in ds if os.path.basename(d) in o.only.split(',')]
    rows = []
    with Pool(o.jobs) as pool:
        for r in pool.imap_unordered(score_pair, ds):
            if r is None: continue
            rows.append(r)
            if o.out:
                with open(o.out, 'a') as f: f.write(json.dumps(r, default=str) + '\n')
    summ = defaultdict(Counter)
    for r in rows:
        for k, (res, _) in r.get('v', {}).items(): summ[(k, r.get('year'), r.get('layout'))][res] += 1
        if 'error' in r: summ[('error', r.get('year'), None)]['ERR'] += 1
    for k in sorted(summ, key=str): print(k, dict(summ[k]))


if __name__ == '__main__':
    main()
