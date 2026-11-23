"""Rule (d) in the product save gate (c7x-opusyears 2026-11-23): a record split across partition members ENDS its member.

Revit-written files: 42/42 split records on 4 samples 2020-2026 end their member; sweep 2026-11-23: 0 violations on 77 Autodesk corpus samples
and on 324 VM-judged outputs (259 PASS), so the rule never refuses a file Revit wrote or accepted. Test: on an Autodesk sample, merge the member
that holds the last piece of a split record with the next member of the same section (frames regenerated, so the frame layer is clean and no
terminator moves); the product gate (save._frame_check) must refuse it BY DEFAULT and accept it only with RVTBALLET_SPLIT_CHECK=0.
Autodesk samples (local corpus) only."""
import os, sys, glob, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
WL = os.path.expanduser('~/rvt-research/write-lab')
sys.path[:0] = [os.path.join(HERE, '..'), os.path.join(HERE, '..', 'tools'), WL]
import rvt_terminator_check as TC

os.environ.pop('RVTBALLET_SPLIT_CHECK', None); os.environ.pop('RVTBALLET_TERM_CHECK', None)
n = 0
for pat in ('2021/*Construction-DefaultMetric.rte', '2023/*Construction-DefaultMetric.rte', '2020/*', '2024/*'):
    for src in sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/' + pat))):
        if os.path.getsize(src) > 40e6 or not src.endswith(('.rte', '.rvt')): continue
        T = tempfile.mkdtemp(); os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c')
        os.environ.setdefault('EXACT', '1'); os.environ.setdefault('KEEPREST', '1')
        from rvtballet import save
        import wledit, cfb, framegen, bisect, rvt_frames_regen as R
        a = open(src, 'rb').read(); S = cfb.CFB(a).streams(); W = R.id_width(S); ed = wledit.Editor(src); hit = None
        for pn in sorted(p for p in S if p.startswith('Partitions/')):
            pt = ed.part(pn)
            if pt.n < 3: continue
            raws = [bytes(m['raw']) for m in pt.mem]; offs = [0]
            for r in raws: offs.append(offs[-1] + len(r))
            for s0, s1 in framegen.sections([len(g) for g in pt.gaps], len(raws)):
                recs, bj = framegen.walk_section2(raws, offs, s0, s1, W); st = [q + 4 for q, h in recs]
                for j in range(len(st) - 1):
                    k0 = bisect.bisect_right(offs, st[j]) - 1; k1 = bisect.bisect_left(offs, st[j + 1]) - 1
                    if k1 > k0 and st[j + 1] == offs[k1 + 1] and k1 + 1 < s1 and len(pt.gaps[k1]) == 32 and len(raws[k1]) + len(raws[k1 + 1]) < 131071:
                        hit = (pn, k1); break
                if hit: break
            if hit: break
        if not hit: continue
        pn, k = hit; pt = ed.part(pn); pt.LIMIT = 10 ** 9
        x, y = pt.mem[k], pt.mem[k + 1]
        x['raw'] = bytearray(bytes(x['raw']) + bytes(y['raw'])); x['dirty'] = True
        del pt.mem[k + 1]; del pt.gaps[k]; pt.n -= 1
        dst = T + '/merged' + os.path.splitext(src)[1]; ed.save(dst); b = open(dst, 'rb').read()
        sb = bytes(cfb.CFB(b).streams()[pn].data)
        if R.stream_mismatches(pn, sb, W) or TC.stream_violations(sb, W): continue      # must isolate rule (d)
        assert TC.stream_split_violations(sb, W), 'merge did not leave a record after the last piece of a split record'
        os.environ['RVTBALLET_FRAME_CHECK'] = '1'
        save._frame_check(a, a)
        try: save._frame_check(a, b); refused = False
        except save.OutputUnreadable as ex: refused = 'member-layout check' in str(ex)
        assert refused, (src, 'record after a split record in the same member was accepted by the default gate')
        os.environ['RVTBALLET_SPLIT_CHECK'] = '0'; save._frame_check(a, b); os.environ.pop('RVTBALLET_SPLIT_CHECK')
        n += 1; print('ok:', os.path.basename(src), pn, 'members', k, k + 1, 'merged')
        break
    if n: break
assert n or not glob.glob(os.path.expanduser('~/rvt-research/corpus/20*/*')), 'no Autodesk sample with a mergeable split record'
print('PASS test_split_record_member_rule' if n else 'SKIP: no corpus')
