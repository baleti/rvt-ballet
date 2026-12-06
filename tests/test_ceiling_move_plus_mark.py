"""c7x-opusmoves queue 176: ceiling move (default ON 2024-2026) + Mark on the SAME ceiling in ONE save, both op orders. Each must be
  - refused cleanly: no output, input bytes unchanged, or
  - exact: vs the move-only output the only differing element is the ceiling and its Mark reads back, AND vs the Mark-only output
    exactly the elements the move-only save changed differ (so the move was not lost when the record was written twice).
Product CLI path (savegate SAVE AS). Bases: Revit-made ceilings on the Autodesk 2024/2025/2026 Construction templates (local twins
c2ce24/25/26, kept local); missing bases are skipped. RVT_TEST_TIMEOUT=7200."""
import os, sys, hashlib, subprocess, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, R)
PAIRS = (('c2ce24', '301555'), ('c2ce25', '302646'), ('c2ce26', '303689'))
if os.environ.get('Q176_CASES'): PAIRS = tuple(tuple(x.split(':')) for x in os.environ['Q176_CASES'].split(','))      # e.g. c2fl24:301555 (queue 187: floors)
CASES = [(os.path.expanduser('~/c2x-diff/%s/after.rte' % d), e) for d, e in PAIRS]
CASES = [c for c in CASES if os.path.isfile(c[0])]
if os.environ.get('Q176_YEARS'): CASES = [c for c in CASES if any(('c2ce' + y[-2:]) in c[0] for y in os.environ['Q176_YEARS'].split(','))]
if not CASES: print('skip'); sys.exit(0)
MARK = 'q176mk'
env = dict(os.environ, RVT_CORE_NOCACHE='1', RVTPLAT_MEM_GB=os.environ.get('RVTPLAT_MEM_GB', '3.2'))
for k in ('RVTBALLET_ENABLE_CEILINGMOVE', 'RVTBALLET_MOVE_ANY', 'RVTBALLET_EDIT_BACKEND'): env.pop(k, None)
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
outs = []


def edit(B, args):
    h0 = sha(B); o = tempfile.mktemp(suffix='.rte', prefix='cemark-'); outs.append(o)
    r = subprocess.run([sys.executable, '-c', 'from rvtballet.cli import main; main()', 'edit', B] + args + ['-o', o], cwd=R,
                       env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert sha(B) == h0, (args, 'INPUT CHANGED')
    return (o if os.path.isfile(o) else None), (r.stdout + r.stderr)


def dk(a, b): return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


def dk_el(a, b, allowed_streams):
    """element-level difference; a raw stream hash may differ only for streams the move itself changed (the partition that holds
    the edited record: writing the record again re-deflates its container). Any other stream or meta key differing is returned."""
    return [k for k in dk(a, b) if not (k.startswith('stream:Partitions/') and k in allowed_streams)]


try:
    from rvtballet import save
    A = save._cached_adapter()
    snap = lambda p: A().snapshot(open(p, 'rb').read())
    for B, CE in CASES:
        mv, mk = ['--move', CE, '1', '0', '0'], ['--set-string', CE, 'Mark', MARK]
        om, logm = edit(B, mv); assert om, ('control: default ceiling move not written', B, logm[-300:])
        ok, logk = edit(B, mk)
        if ok is None:      # no stored Mark on a fresh element (Revit stores it only once set): the Mark op is refused, so the whole save must be
            assert 'not stored' in logk and 'too_big' not in logk, ('control: Mark refused for another reason', B, logk[-300:]); os.unlink(om)
            for args in (mv + mk, mk + mv):
                o, log = edit(B, args); assert o is None and ('refused' in log or 'Refused' in log), ('ESCAPE: partial save (move written, Mark refused)', B, args, log[-300:])
                print(B[-20:], 'no stored Mark: whole save refused:', ' '.join(args))
            continue
        s0, sm, sk = snap(B), snap(om), snap(ok)
        moved = dk(s0, sm)
        ck = [k for k in sm if k.startswith('el:') and k.split(':')[1].split('/')[0].split('#')[0] == CE]
        assert len(ck) == 1 and ck[0] in moved, ('ceiling key', ck, moved[:5])
        for p in (om, ok): os.unlink(p)
        for args in (mv + mk, mk + mv):
            o, log = edit(B, args)
            if o is None:
                assert 'refused' in log or 'Refused' in log, (args, 'no output and no refusal text', log[-300:]); assert 'too_big' not in log and 'memory' not in log.lower(), ('INCONCLUSIVE: refused for memory, raise RVTPLAT_MEM_GB', args, log[-300:]); print(B[-20:], 'refused cleanly:', ' '.join(args), '|', [l for l in log.splitlines() if 'refused' in l.lower()][-1][:200]); continue
            s = snap(o)
            assert dk_el(sm, s, moved) == ck, ('ESCAPE: move+Mark differs from move-only beyond the ceiling', B, args, dk_el(sm, s, moved)[:10])
            assert save._read_params(open(o, 'rb').read())[int(CE)]['params'].get('Mark') == MARK, ('ESCAPE: Mark does not read back', B, args)
            assert dk_el(sk, s, moved) == dk_el(s0, sm, moved), ('ESCAPE: move lost or widened vs Mark-only', B, args, dk_el(sk, s, moved)[:10], moved[:10])
            os.unlink(o); print(B[-20:], 'exact:', ' '.join(args))
finally:
    for o in outs:
        if os.path.isfile(o): os.unlink(o)
print('pass')
