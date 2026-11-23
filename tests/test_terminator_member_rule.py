"""Chain terminators END their partition member (c7x-opusyears 2026-11-23).

Revit 2021 refused (CorruptModelException) a 4000-char Comments edit whose member re-cut carried a chain terminator (record id all ones, empty body) into the
middle of the next section's member, although every 32-byte frame field matched the payload-derived model (rvt_frames_regen 286/286). In every Revit-written
sample 2017-2026 each terminator is the last record of its member. This test pins:
  A. the checker (tools/rvt_terminator_check.violations_of_partition) on synthetic members: terminator at member end OK, terminator mid-member BAD;
  B. write-lab wlpart.Partition.cascade on synthetic members: the overflow of a grown member is re-cut so that no terminator lands mid-member
     (before the fix the terminator was carried into the following section's member);
  C. the product save gate (save._frame_check) refuses an Autodesk-sample output whose frames are rule-clean but whose terminator sits mid-member
     (members merged across a terminator, frames regenerated), accepts the unchanged sample, and is bypassed only with RVTBALLET_TERM_CHECK=0.
Synthetic data and Autodesk samples (local corpus) only."""
import os, sys, glob, struct, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
WL = os.path.expanduser('~/rvt-research/write-lab')
sys.path[:0] = [os.path.join(HERE, '..'), os.path.join(HERE, '..', 'tools'), WL]
import rvt_terminator_check as TC
import wlpart

ONES = 0xffffffff
hrec = lambda i, n: struct.pack('<II', i, n) + b'h' * n + struct.pack('<I', 0xa0a0a0a0)            # header-region record (W=4): id, len, body, then the A field of the next record
rrec = lambda i, n: struct.pack('<III', i, 7, n) + b'r' * n + struct.pack('<I', 0xa1a1a1a1)        # record-region record (hs 16): id, x, len, body, A
TERM = hrec(ONES, 0)

# A. checker
sec_a = b''.join(hrec(i, 20) for i in range(1, 6)) + TERM
sec_b = b''.join(rrec(100 + i, 20) for i in range(3))
good = [sec_a, sec_b]
assert TC.violations_of_partition(good, [32], 4) == ([], 1), TC.violations_of_partition(good, [32], 4)
bad = [sec_a[:-30], sec_a[-30:] + sec_b]                     # terminator inside the 2nd member, followed by the next records
v, nt = TC.violations_of_partition(bad, [32], 4)
assert nt == 1 and len(v) == 1 and v[0][0] == 1 and v[0][2] == len(sec_b), (v, nt)
split = [sec_a[:-8], sec_a[-8:] + sec_b]                     # cut through the terminator itself
assert len(TC.violations_of_partition(split, [32], 4)[0]) == 1
print('A ok: checker')

# A2. rule (d): a record larger than the space, split across members, ends its member
big = rrec(300, 400)                                          # 416 B record
sec = TERM[:0] + b''.join(hrec(i, 20) for i in range(1, 3)) + TERM
okp = [sec + big[:100], big[100:], rrec(301, 20)]                # last piece of the split record ends member 1
assert TC.split_violations_of_partition(okp, [32, 32], 4) == [], TC.split_violations_of_partition(okp, [32, 32], 4)
badp = [sec + big[:100], big[100:] + rrec(301, 20)]              # the next record shares the member with the last piece
v = TC.split_violations_of_partition(badp, [32], 4)
assert len(v) == 1 and v[0][0] == 1 and v[0][2] == 36, v
print('A2 ok: split-record rule')


# B. cascade: header region (member 0, ends at its terminator), then record-region members; member 2 ends at a RECORD-REGION terminator (id all ones,
# empty body, as in Revit 2021 Construction Partitions/53 member 45), member 3 is the next section in the same region (same hs, frame code 4): the case that broke
def fake_partition(raws, limit):
    pt = object.__new__(wlpart.Partition)
    pt.hs = 16; pt.legacy = False; pt.LIMIT = limit; pt.n = len(raws); pt.gaps = [bytearray(32) for _ in raws[:-1]]
    pt.mem = [dict(raw=bytearray(r), orig=bytes(r), dirty=False, delta=0, hs=(12 if k == 0 else 16), gzhdr=b'') for k, r in enumerate(raws)]
    return pt


RTERM = rrec(ONES, 0)
mh = b''.join(hrec(i, 20) for i in range(1, 3)) + TERM
m0 = b''.join(rrec(i, 20) for i in range(10, 18))           # 8 x 36 B = 288 B, grown past the limit by an edit
m1 = b''.join(rrec(i, 20) for i in range(20, 23)) + RTERM   # ends at the terminator (as Revit writes it)
m2 = b''.join(rrec(200 + i, 20) for i in range(3))          # next section, same region
pt = fake_partition([mh, m0[:-72], m1, m2], 200)
pt.mem[1]['raw'] = bytearray(m0); pt.mem[1]['dirty'] = True; pt.mem[1]['delta'] = 72
pt.cascade()
raws = [bytes(m['raw']) for m in pt.mem]
assert b''.join(raws) == mh + m0 + m1 + m2, 'cascade changed the payload'
assert all(len(r) <= 200 for r in raws), [len(r) for r in raws]
v, nt = TC.violations_of_partition(raws, [32] * (len(raws) - 1), 4)
assert nt == 2 and not v, ('terminator left mid-member by the re-cut', v, nt, [len(r) for r in raws])
assert raws[-1] == m2, 'the next section member must stay untouched'
print('B ok: cascade keeps the terminator at a member end', [len(r) for r in raws])

# C. product gate on an Autodesk sample
n = 0
for pat in ('2021/*Construction-DefaultMetric.rte', '2023/*Construction-DefaultMetric.rte'):
    fs = sorted(glob.glob(os.path.expanduser('~/rvt-research/corpus/' + pat)))
    if not fs: continue
    T = tempfile.mkdtemp(); os.environ.update(RVTBALLET_EDIT_BACKEND='rvtedit', SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c')
    os.environ.setdefault('EXACT', '1'); os.environ.setdefault('KEEPREST', '1')
    from rvtballet import save
    import wledit, cfb, rvt_frames_regen as R
    src = fs[0]; a = open(src, 'rb').read(); assert TC.check(src)[0] == [], 'Revit-written sample breaks the rule'
    ed = wledit.Editor(src); S = cfb.CFB(a).streams(); W = R.id_width(S)
    pn = max((p for p in S if p.startswith('Partitions/')), key=lambda p: ed.part(p).n)
    pt = ed.part(pn); pt.LIMIT = 10 ** 9
    raws = [bytes(m['raw']) for m in pt.mem]; offs = [0]
    for r in raws: offs.append(offs[-1] + len(r))
    # the first member that ends at a terminator and is followed (same section, 32-byte frame) by a member: merge the two
    import framegen
    tends = set()
    for s0, s1 in framegen.sections([len(g) for g in pt.gaps], len(raws)):
        recs, bj = framegen.walk_section2(raws, offs, s0, s1, W)
        tends |= {q + 4 + h for q, h in recs if bj[q + 4 - offs[s0]:q + 8 - offs[s0]] == b'\xff' * 4}
    k = next(k for k in range(1, len(raws) - 1) if offs[k + 1] in tends and len(pt.gaps[k]) == 32 and len(pt.gaps[k - 1]) == 32 and len(raws[k]) + len(raws[k + 1]) < 131071)
    x, y = pt.mem[k], pt.mem[k + 1]
    x['raw'] = bytearray(bytes(x['raw']) + bytes(y['raw'])); x['dirty'] = True
    del pt.mem[k + 1]; del pt.gaps[k]; pt.n -= 1
    dst = T + '/merged' + os.path.splitext(src)[1]; ed.save(dst); b = open(dst, 'rb').read()      # framegen regenerates every frame: frame layer clean
    sb = bytes(cfb.CFB(b).streams()[pn].data)
    assert not R.stream_mismatches(pn, sb, W), 'frames not clean: the case must isolate the terminator rule'
    assert TC.stream_violations(sb, W), 'merge did not put a terminator mid-member'
    os.environ['RVTBALLET_FRAME_CHECK'] = '1'; os.environ['RVTBALLET_TERM_CHECK'] = '1'
    save._frame_check(a, a)
    try: save._frame_check(a, b); refused = False
    except save.OutputUnreadable as ex: refused = 'member-layout check' in str(ex)
    assert refused, (src, 'mid-member terminator with clean frames was accepted')
    os.environ['RVTBALLET_TERM_CHECK'] = '0'; save._frame_check(a, b); os.environ['RVTBALLET_TERM_CHECK'] = '1'      # without the rule the frame gate alone accepts it
    n += 1; print('C ok:', os.path.basename(src), pn, 'members', k, k + 1, 'merged')
    break
if not n: print('C skipped: no Autodesk sample in ~/rvt-research/corpus')
print('PASS test_terminator_member_rule')
