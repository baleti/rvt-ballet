"""solver.newlayer (lane core, c3x-opussolvercore): new-layer ADD composer with the COPY SET as a parameter (LAB, Autodesk samples only).
Same steps as tools/rvt_add_newlayer.py (c2x-opusadds q119-q121, generated here from its source so the two cannot drift):
copy_mode 'twin' = Revit's own copies (byte-checked against the twin); 'none' = ABLATION: the new layer holds ONLY the new records, no
superseding copies, no row re-pointed (question: does Revit need the copy set at all? c2x-opusadds item 126).
python3 -m solver.newlayer BASE X OUT [twin|none]"""
import os, sys, struct, subprocess, tempfile, shutil
_T = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools')
if _T not in sys.path: sys.path.insert(0, _T)
import rvt_add_newlayer as _M
from rvt_add_newlayer import *      # rows, part_ids, joined, stub_stream, refuse, HERE ...
HERE = _M.HERE
def build(base, X, stubf, out, copy_mode='twin'):
    import cfb, rvtgen, adiff, wledit
    from genlib2 import restamp
    import rvt_add_replay4 as R4, rvt_layout_guard as LG
    if os.path.exists(out): refuse('output exists')
    if len({os.path.realpath(p) for p in (base, X, out)} | ({os.path.realpath(stubf)} if stubf != '-' else {'-'})) < 4: refuse('inputs and output must be four different files')
    LG.same_year(base, X)
    SB = cfb.CFB(open(base, 'rb').read()).streams(); SX = cfb.CFB(open(X, 'rb').read()).streams()
    pb = sorted((n for n in SB if n.startswith('Partitions/')), key=lambda n: int(n.split('/')[1]))
    px = sorted((n for n in SX if n.startswith('Partitions/')), key=lambda n: int(n.split('/')[1]))
    newp = 'Partitions/%d' % (int(pb[-1].split('/')[1]) + 1)
    if px != pb + [newp]: refuse('X is not BASE plus one new partition %s (BASE %s, X %s)' % (newp, pb, px))
    for n in pb:
        if bytes(SB[n].data) != bytes(SX[n].data): refuse('X changed the existing partition %s (not Revit\'s incremental layout)' % n)
    if stubf == '-': stub = stub_stream(bytes(SB[pb[-1]].data))
    else:
        ss = cfb.CFB(open(stubf, 'rb').read()).streams(); sk = [n for n in ss if n.startswith('Partitions/') and len(ss[n].data) < 1024]
        if len(sk) != 1: refuse('STUB must hold exactly one partition stream under 1 KB (found %s)' % sk)
        stub = bytes(ss[sk[0]].data)
    eb, rb, RW, F = rows(base); ex, rx, _, _ = rows(X)
    GA = rvtgen.Gen(base); first = GA.nextid; newids = sorted(i for i in rx if i not in rb)
    if not newids or newids[0] < first: refuse('new ids of X do not start at or after the base\'s next id %d (%s)' % (first, newids[:8]))
    if newids != list(range(first, first + len(newids))): print('id gap: Revit allocated and discarded ids inside the add (%d new ids span %d..%d); kept as in X' % (len(newids), newids[0], newids[-1]))
    ids = part_ids(X, newp)
    if not set(newids) <= set(ids): refuse('new ids missing from X\'s new partition: %s' % sorted(set(newids) - set(ids))[:8])
    copies = [i for i in ids if i in rb]
    if copy_mode == 'none': ids = [i for i in ids if i not in rb]      # ABLATION: new records only, no superseding copies
    tops = [struct.unpack_from('<3I', rx[i], 8) for i in newids]; EP = tops[0][0]
    if any(t[0] != EP or t[1] != EP or t[2] not in (EP, 0xffffffff) for t in tops): refuse('new rows of X are not (EP,EP,EP|-1): %s' % tops[:4])
    touched = {}
    for i in rb:
        if rx.get(i) == rb[i]: continue
        if i not in rx: refuse('X dropped the row of %d' % i)
        a, b_ = rb[i], rx[i]
        if a[:8] != b_[:8] or a[8:12] != b_[8:12] or a[20:] != b_[20:]: refuse('row of %d changed outside f1/f2' % i)
        f1, f2 = struct.unpack_from('<2I', b_, 12)
        if f1 != EP or f2 not in (EP, struct.unpack_from('<I', a, 16)[0]): refuse('row of %d re-pointed to (%d,%d), not the new episode %d' % (i, f1, f2, EP))
        touched[i] = (f1, f2)
    if copy_mode == 'none': touched = {}      # ABLATION: no row re-pointed
    elif not set(touched) <= set(copies): refuse('re-pointed rows without a copy in the new partition: %s' % sorted(set(touched) - set(copies))[:8])
    print('new partition', newp, 'new', len(newids), 'copies', len(copies), 'rows re-pointed', len(touched), 'EP', EP)
    tmp = tempfile.mkdtemp(prefix='.newlayer.', dir=os.path.dirname(os.path.abspath(out)))
    try:
        # 1 stub
        c = cfb.CFB(open(base, 'rb').read())
        tmpl = next(e for e in c.entries if e.type == 2 and c.path(e).lstrip('/') == pb[-1])
        cfb.add_stream(c, 'Partitions', newp.split('/')[1], stub, template=tmpl); s0 = os.path.join(tmp, 's0.rvt'); cfb.write(c, s0)
        # 2 records + Latest
        os.environ['WL_PIECES'] = '1'; os.environ['WL_GROW_LAST'] = '1'; os.environ['RVT_ADD_DAMAGE_GATE'] = '0'      # intermediate only: bookkeeping comes in step 4; the final file is gated below
        g = rvtgen.Gen(s0, part=newp); W = g.W; GX = rvtgen.Gen(X, part=newp)
        for i in ids:
            T = GX.template(i); g.new.append((bytes(T['hdr']), g.stamp(bytes(T['rec'])), restamp(bytes(T['item']), W), i))
            if i not in rb: g.rows.append(bytes(T['row']))
        g.nextid = GX.nextid;      # X's ElemTable counter (covers discarded ids); the final ElemTable must equal X's anyway
        g.itag = GX.template(newids[0])['item'][W + 8:W + 10]
        xa, xx = adiff.graw(base, 'Global/Latest'), adiff.graw(X, 'Global/Latest')
        try:
            anc = R4.anchors(xa, R4.diff_events(xa, xx))
            if R4.apply(xa, anc, lambda b: b) != xx: raise AssertionError('Latest replay onto BASE does not give X')
        except AssertionError as e: refuse(str(e))
        g.latest_edits = [('Latest', lambda raw: R4.apply(raw, anc, lambda b: b))]; g.edits = []
        s1 = os.path.join(tmp, 's1.rvt'); LG.atomic_commit(g, s1, base)
        del os.environ['RVT_ADD_DAMAGE_GATE']
        # 3 fold the stub's terminator members
        e = wledit.Editor(s1); pt = e.part(newp); k = 1
        while k < pt.n:
            m = pt.mem[k]
            if len(m['orig']) <= 24 and len(pt.gaps[k - 1]) == 32 and len(pt.mem[k - 1]['raw']) + len(m['raw']) <= pt.LIMIT:
                p = pt.mem[k - 1]; p['raw'] = bytearray(bytes(p['raw']) + bytes(m['raw'])); p['dirty'] = True; p['delta'] = p.get('delta', 0) + len(m['raw'])
                del pt.mem[k]; del pt.gaps[k - 1]; pt.n -= 1; continue
            k += 1
        s1m = os.path.join(tmp, 's1m.rvt'); e.save(s1m)
        # 4 episode bookkeeping
        s2 = os.path.join(tmp, 's2.rvt')
        r = subprocess.run([sys.executable, os.path.join(HERE, 'rvt_new_episode.py'), base, s1m, s2], capture_output=True, text=True)
        if r.returncode != 0 or not os.path.exists(s2): refuse('rvt_new_episode failed: %s' % (r.stderr or r.stdout)[-300:])
        # 5 re-pointed rows = X's triples
        def et(raw):
            raw = bytearray(raw); n = struct.unpack_from('<I', raw, 2)[0]
            for k_ in range(n):
                o = 6 + RW * k_; i = struct.unpack_from(F, raw, o)[0]
                if i in touched: struct.pack_into('<2I', raw, o + 12, *touched[i])
            return bytes(raw)
        e2 = wledit.Editor(s2); e2.global_edit('Global/ElemTable', et); s3 = os.path.join(tmp, 's3.rvt'); e2.save(s3)
        # checks against X
        if copy_mode == 'twin' and joined(s3, newp) != joined(X, newp): refuse('the rebuilt %s does not hold X\'s records byte for byte' % newp)
        if copy_mode == 'twin' and adiff.graw(s3, 'Global/ElemTable') != ex: refuse('the ElemTable differs from X\'s')
        if adiff.graw(s3, 'Global/Latest') != xx: refuse('Global/Latest differs from X\'s')
        S3 = cfb.CFB(open(s3, 'rb').read()).streams()
        for n in pb:
            if bytes(S3[n].data) != bytes(SB[n].data): refuse('existing partition %s changed' % n)
        from rvtballet import save as _sv
        try: _sv._refuse_bad_output(open(s3, 'rb').read())
        except Exception as x: refuse('output fails the product damage gate (%s)' % str(x)[:200])
        os.replace(s3, out); print('wrote', out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    a = sys.argv[1:]
    build(a[0], a[1], '-', a[2], a[3] if len(a) > 3 else 'twin')
