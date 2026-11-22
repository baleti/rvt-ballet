"""c6x-rvtwrite item 10 PROBE (experimental, Autodesk sample only, not wired into the product): replay the numeric record deltas of a Revit-made floor move onto the ORIGINAL file.
usage: rvt_move_floor_probe.py BASE.rvt REVIT_MOVED.rvt OUT.rvt EID[,EID...]   (EIDs = records whose body differs in REVIT_MOVED; headers are NOT touched)
Each record's differing byte runs (same length required) are copied from the Revit-made file; anything of a different length refuses with nothing written."""
import sys, os
for lib in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab'): sys.path.insert(0, os.path.expanduser(lib))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import rvtedit
from rvtballet import edit as E
base, moved, out, ids = sys.argv[1], sys.argv[2], sys.argv[3], [int(x) for x in sys.argv[4].split(',')]
ea = rvtedit.Edit(base); eb = rvtedit.Edit(moved); n = 0
for eid in ids:
    A = E._body(ea, eid); B = E._body(eb, eid)
    ta = ea.g.e.trace(eid); tb = eb.g.e.trace(eid)
    sa, ee = ta[3][0][2], ta[4]; sb, eb_ = tb[3][0][2], tb[4]
    ra = bytes(A[sa:ta[3][-1][3]]); rb = bytes(B[sb:tb[3][-1][3]])
    if len(ra) != len(rb): sys.exit('REFUSED: record %d length differs (%d vs %d); nothing written' % (eid, len(ra), len(rb)))
    runs = []; i = 0
    while i < len(ra):
        if ra[i] != rb[i]:
            j = i
            while j + 1 < len(ra) and ra[j + 1] != rb[j + 1]: j += 1
            runs.append((sa + i, j - i + 1, rb[i:j + 1])); i = j + 1
        else: i += 1
    if runs: ea._rec_edit(eid, runs); n += len(runs)
    print(eid, len(runs), 'runs')
ea.save(out); print('wrote', out, n, 'runs')
