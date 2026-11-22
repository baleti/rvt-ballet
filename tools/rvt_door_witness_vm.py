"""c1x-rvtdel item 141: make a Revit-saved base with ONE door hosted in a wall, in the offline Revit VM, for the delete-door witness of a year that has no
door-bearing Autodesk sample (Snowdon 2025 has none).  usage: WIT_YEAR=2025 python3 tools/rvt_door_witness_vm.py BASE.rvt [OUTDIR]  -> OUTDIR/door.rvt (autodesk sample base only, never client files)"""
import sys, os
sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab/campaign'))
import guest
YEAR = int(os.environ.get('WIT_YEAR', '2025')); base = sys.argv[1]; out = os.path.expanduser(sys.argv[2] if len(sys.argv) > 2 else '~/c1x-door/y%d' % YEAR)
cs = r'''using Autodesk.Revit.DB; using System.Linq; using System.IO;
var app = UIApp.Application;
var d = app.OpenDocumentFile(@"C:\wl\door_base.rvt");
var syms = new FilteredElementCollector(d).OfCategory(BuiltInCategory.OST_Doors).OfClass(typeof(FamilySymbol)).Cast<FamilySymbol>().ToList();
Console.WriteLine("door symbols " + syms.Count);
if (syms.Count == 0) {
  var root = Directory.GetDirectories(@"C:\ProgramData\Autodesk", "RVT*").SelectMany(x => Directory.GetFiles(x, "*.rfa", SearchOption.AllDirectories)).Where(f => f.Contains("Doors") && f.Contains("Single")).ToList();
  Console.WriteLine("rfa found " + root.Count);
  if (root.Count > 0) using (var t = new Transaction(d, "lf")) { t.Start(); Family fam; d.LoadFamily(root[0], out fam); t.Commit(); }
  syms = new FilteredElementCollector(d).OfCategory(BuiltInCategory.OST_Doors).OfClass(typeof(FamilySymbol)).Cast<FamilySymbol>().ToList();
}
var wall = new FilteredElementCollector(d).OfClass(typeof(Wall)).Cast<Wall>().First(w => w.Location is LocationCurve lc && lc.Curve.Length > 8 && w.Document.GetElement(w.LevelId) != null);
var lc2 = (LocationCurve)wall.Location; var p = lc2.Curve.Evaluate(0.5, true);
using (var t = new Transaction(d, "door")) { t.Start(); var s = syms.First(); if (!s.IsActive) s.Activate(); d.Regenerate();
  var i = d.Create.NewFamilyInstance(p, s, wall, (Level)d.GetElement(wall.LevelId), Autodesk.Revit.DB.Structure.StructuralType.NonStructural); Console.WriteLine("door " + i.Id + " host " + wall.Id); t.Commit(); }
d.SaveAs(@"C:\wl\out\door.rvt", new SaveAsOptions { OverwriteExistingFile = true }); d.Close(false); Console.WriteLine("done");'''
os.makedirs(out, exist_ok=True)
with guest.vmlock():
    guest.put(base, 'C:/wl/door_base.rvt'); p = guest.fresh(YEAR)
    o = guest.run_job(YEAR, p, cs, 'doorwit', 3000); print(o[-1500:])
    guest.get('C:/wl/out/door.rvt', out + '/door.rvt', 900); guest.down(YEAR)
