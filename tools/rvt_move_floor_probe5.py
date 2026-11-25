"""c6x-rvtwrite item 10 PROBE 5 (experimental, Autodesk sample only): probe 1-4 record replay + the Global/ElemTable, Global/History, Global/DocumentIncrementTable streams copied from Revit's own moved file.
usage: rvt_move_floor_probe5.py BASE.rvt REVIT_MOVED.rvt OUT.rvt EID[,EID...]"""
import sys, os
for lib in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab'): sys.path.insert(0, os.path.expanduser(lib))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import rvtedit, rvtw
from rvtballet import edit as E
base, moved, out, ids = sys.argv[1], sys.argv[2], sys.argv[3], [int(x) for x in sys.argv[4].split(',')]
ea = rvtedit.Edit(base); eb = rvtedit.Edit(moved)
for eid in ids:
    A = E._body(ea, eid); B = E._body(eb, eid); ta = ea.g.e.trace(eid); tb = eb.g.e.trace(eid)
    sa, sb = ta[3][0][2], tb[3][0][2]; ra = bytes(A[sa:ta[3][-1][3]]); rb = bytes(B[sb:tb[3][-1][3]])
    if len(ra) != len(rb): sys.exit('REFUSED: record %d length differs' % eid)
    runs = []; i = 0
    while i < len(ra):
        if ra[i] != rb[i]:
            j = i
            while j + 1 < len(ra) and ra[j + 1] != rb[j + 1]: j += 1
            runs.append((sa + i, j - i + 1, rb[i:j + 1])); i = j + 1
        else: i += 1
    if runs: ea._rec_edit(eid, runs)
def raw_of(ed, name):
    c = ed.g.e.m.c; s = rvtw.Stream(c.streams()[name].data); P = s.payload; st0 = P.find(rvtw.GZ); return rvtw.read_member(P, st0)[0]
for name in ('Global/ElemTable', 'Global/History', 'Global/DocumentIncrementTable'):
    new = raw_of(eb, name); ea.g.e.global_edit(name, lambda raw, new=new: new)
ea.save(out); print('wrote', out)
