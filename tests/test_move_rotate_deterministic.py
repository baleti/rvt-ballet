"""c1x-rvtmove item 106: the same move and the same rotate applied twice to the same source (separate processes' worth of state: fresh sessions) give byte-identical output (no timestamps/random in the writer). Offline only, not a VM verdict."""
import os, sys, hashlib
os.environ.setdefault("RVTBALLET_ROOMBOUND_WITH_ROOMS", "1")  # c2x-rvtdiff 117: this test guards something other than the room rule; the rule (q91) refuses the cols2 column move at setup otherwise
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
for p in ('~/rvt-research', '~/rvt-research/write-lab'): sys.path.insert(0, os.path.expanduser(p))
from rvtballet import save, edit
S = os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte')
if not os.path.exists(S) or not save.SaveSessions().available: print('skip'); sys.exit(0)
h = lambda b: hashlib.sha256(b).hexdigest()
for name, op in (('move', {'op': 'move', 'eid': 301595, 'dx': 1.5, 'dy': -0.5}), ('rotate', {'op': 'rotate', 'eid': 301595, 'deg': 90.0})):
    outs = []
    for i in range(2):
        d = save.SaveSessions().doc('m%d' % i, S); nb, _ = edit.apply_full(d.buf, [edit.validate_op(dict(op))]); outs.append(h(nb))
    assert outs[0] == outs[1], (name, 'non-deterministic output', outs)
    assert outs[0] != h(open(S, 'rb').read()), name + ': no change'
    print(name, 'deterministic', outs[0][:12])
print('PASS')
