"""Rule (c) in the product save gate (c4x-opusyears 2026-11-23, see tests/test_cut_rule_full_member.py): a member that ends mid-record is FULL.
Built from the rule (d) gate test. Old docstring of that test follows for the shared setup.

Rule (d) in the product save gate (c7x-opusyears 2026-11-23): a record split across partition members ENDS its member.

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

os.environ.pop('RVTBALLET_SPLIT_CHECK', None); os.environ.pop('RVTBALLET_CUT_CHECK', None); os.environ.pop('RVTBALLET_TERM_CHECK', None)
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
                    k = bisect.bisect_right(offs, st[j]) - 1
                    if k + 1 < s1 and offs[k + 1] < st[j + 1] and offs[k + 1] - 100 > st[j] and len(raws[k + 1]) + 100 < 131072 and offs[k + 2] >= st[j + 1] and len(pt.gaps[k]) == 32:
                        hit = (pn, k); break
                if hit: break
            if hit: break
        if not hit: continue
        pn, k = hit; pt = ed.part(pn); pt.LIMIT = 10 ** 9
        x, y = pt.mem[k], pt.mem[k + 1]; tail = bytes(x['raw'])[-100:]
        x['raw'] = bytearray(bytes(x['raw'])[:-100]); y['raw'] = bytearray(tail + bytes(y['raw'])); x['dirty'] = y['dirty'] = True
        dst = T + '/movedcut' + os.path.splitext(src)[1]; ed.save(dst); b = open(dst, 'rb').read()
        sb = bytes(cfb.CFB(b).streams()[pn].data)
        if R.stream_mismatches(pn, sb, W) or TC.stream_violations(sb, W) or TC.stream_split_violations(sb, W): print('skip (not isolated):', os.path.basename(src)); continue      # must isolate rule (c)
        assert TC.stream_cut_violations(sb, W), 'moving the cut did not leave a non-full mid-record member'
        os.environ['RVTBALLET_FRAME_CHECK'] = '1'
        save._frame_check(a, a)
        os.environ['RVTBALLET_CUT_CHECK'] = '1'
        try: save._frame_check(a, b); refused = False
        except save.OutputUnreadable as ex: refused = 'member-layout check' in str(ex)
        assert refused, (src, 'a non-full member ending mid-record was accepted with rule (c) on')
        os.environ['RVTBALLET_CUT_CHECK'] = '0'; save._frame_check(a, b); os.environ.pop('RVTBALLET_CUT_CHECK')
        n += 1; print('ok:', os.path.basename(src), pn, 'member', k, 'cut moved 100 B earlier')
        break
    if n: break
assert n or not glob.glob(os.path.expanduser('~/rvt-research/corpus/20*/*')), 'no Autodesk sample with an isolatable mid-record cut'
print('PASS test_cut_rule_gate' if n else 'SKIP: no corpus')
