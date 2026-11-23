"""rvt_diff_vm.cs_for emits the C# for addlevel/addgrid/addcol/type and rejects unknown ops (offline, no VM)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_diff_vm as m
cs = m.cs_for('addlevel:60;addgrid:0:0:40:0;addcol:12:12;type:5:6', 't', 'C:\\x.rvt')
for needle in ('Level.Create(d, 60)', 'Grid.Create(d', 'NewFamilyInstance(new XYZ(12, 12', 'ChangeTypeId(new ElementId(6L))'):
    assert needle in cs, needle
try: m.cs_for('bogus:1', 't', 'x.rvt'); raise AssertionError('accepted unknown op')
except SystemExit: pass
cs = m.cs_for('addroom:10:7.5;adddoor:0:7.5', 't', 'C:\\x.rvt')      # c3x-opusjudge: Revit-made room/door bases
for needle in ('NewRoom(lv, new UV(10, 7.5))', 'OST_Doors', 'new XYZ(0, 7.5, lv.Elevation), sym, host, lv'):
    assert needle in cs, needle
cs = m.cs_for('addroof:0:0:20:15', 't', 'C:\\x.rvt')
assert 'NewFootPrintRoof(ca, lv, rt, out mca)' in cs and 'new XYZ(20, 15, lv.Elevation)' in cs and 'q[(i + 1) % 4]' in cs, cs[-600:]
cs = m.cs_for('dupfill:46499:WL fp twin', 't', 'C:\\x.rvt')      # c3x-opusjudge 2026-11-23: Revit-made fill pattern clone
assert 'GetElement(new ElementId(46499L))' in cs and 'fp.Name = "WL fp twin"' in cs and 'FillPatternElement.Create(d, fp)' in cs, cs[-600:]
print('diff_vm new ops OK')
