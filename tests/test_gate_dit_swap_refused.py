"""ESCAPE guard (c2x-opusmoves 2026-11-27, Revit 2021 VM j54): a file whose Global/DocumentIncrementTable comes from another save of the same
document (Revit's re-save of the Autodesk 2021 Construction template, which numbers its partition 54) next to the vendor file's Partitions/53
does not open in Revit ('ModificationForbiddenException: Modifying is forbidden because the document is being loaded'), while the same file with
its own table, or with Revit's Latest or History swapped in instead, opens clean. savegate's source_damage must name it (BasicFileInfo increments
and the DIT count vs partition number); the untouched file stays clean. Needs the vendor template and the local Revit-made re-save; skips otherwise."""
import os, sys, tempfile
V = os.path.expanduser('~/rvt-research/corpus/2021/62_Construction-DefaultMetric.rte'); R = os.path.expanduser('~/c2x-diff/opm_lvldel21_5877/base.rte')
if not (os.path.exists(V) and os.path.exists(R)): print('skip'); sys.exit(0)
for p in ('~/src/savegate', '~/rvt-research', '~/rvt-research/write-lab'): sys.path.insert(0, os.path.expanduser(p))
import savegate.adapters as A, wledit, rvtw
def raw(p, st):
    s = rvtw.Stream(wledit.Editor(p).m.c.streams()[st].data); P = s.payload; return rvtw.read_member(P, P.find(rvtw.GZ))[0]
d = raw(R, 'Global/DocumentIncrementTable'); o = os.path.join(tempfile.mkdtemp(), 'dit.rte')
e = wledit.Editor(V); e.global_edit('Global/DocumentIncrementTable', lambda x: d); e.save(o)
dmg = A.RvtAdapter.source_damage(None, open(o, 'rb').read()); ok = A.RvtAdapter.source_damage(None, open(V, 'rb').read()); os.remove(o)
assert not ok, ok
assert any('DocumentIncrementTable' in x for x in dmg), dmg
print('ok: swapped DocumentIncrementTable named:', dmg[0][:90])
