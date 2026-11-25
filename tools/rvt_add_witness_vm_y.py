"""c6x-rvtwrite item 72 (year via WIT_YEAR, default tags A,lvl; 2024 tags as before): ask the REAL Revit 2024 (offline VM) to make one add per class on the Revit-saved Snowdon Structural base, each in its own file, so write-lab can diff ours against Revit's: col (structural column), beam (framing), sheet, view (floor plan), text (note). Outputs ~/c6x-tmp/witness/{A,col,beam,sheet,view,text}.rvt (A = plain resave control). usage: rvt_add_witness_vm.py [BASE]"""
import sys, os
sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab/campaign'))
import guest
YEAR = int(os.environ.get('WIT_YEAR', '2024'))
base = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser('~/c2x-diff/c3xlvl/base.rvt'); out = os.path.expanduser(os.environ.get('WIT_OUT') or '~/c6x-tmp/witness%d' % YEAR)
cs = r'''using Autodesk.Revit.DB; using Autodesk.Revit.DB.Structure; using System.Linq;
class MvPre : IFailuresPreprocessor { public FailureProcessingResult PreprocessFailures(FailuresAccessor fa) { fa.DeleteAllWarnings(); if (fa.GetSeverity() >= FailureSeverity.Error) { Console.WriteLine("FAILMSG " + string.Join("|", fa.GetFailureMessages().Select(m => m.GetDescriptionText()))); return FailureProcessingResult.ProceedWithRollBack; } return FailureProcessingResult.Continue; } }
var app = UIApp.Application;
app.FailuresProcessing += (s0, e0) => { var fa = e0.GetFailuresAccessor(); fa.DeleteAllWarnings(); if (fa.GetSeverity() >= FailureSeverity.Error) { Console.WriteLine("FAILMSG " + string.Join("|", fa.GetFailureMessages().Select(m => m.GetDescriptionText()))); e0.SetProcessingResult(FailureProcessingResult.ProceedWithRollBack); } else e0.SetProcessingResult(FailureProcessingResult.Continue); };
Action<string, Action<Document>> job = (tag, act) => {
  try {
    var d = app.OpenDocumentFile(@"C:\wl\wit_base.rvt");
    if (act != null && tag.EndsWith("mv")) act(d); else if (act != null) using (var t = new Transaction(d, "x")) { t.Start(); act(d); t.Commit(); }
    d.SaveAs(@"C:\wl\out\w_" + tag + ".rvt", new SaveAsOptions { OverwriteExistingFile = true });
    d.Close(false); Console.WriteLine("ok " + tag);
  } catch (Exception e) { Console.WriteLine("FAIL " + tag + " " + e.Message); }
};
var Tags = "@@TAGS@@";
Func<Document, BuiltInCategory, FamilySymbol> sym = (d, c) => { var s = new FilteredElementCollector(d).OfCategory(c).OfClass(typeof(FamilySymbol)).Cast<FamilySymbol>().First(); if (!s.IsActive) s.Activate(); return s; };
Func<Document, Level> lvl = d => new FilteredElementCollector(d).OfClass(typeof(Level)).Cast<Level>().OrderBy(l => l.Elevation).First();
if (Tags.Contains("|A|")) job("A", null);
if (Tags.Contains("|lvl|")) job("lvl", d => { var l = Level.Create(d, 55.0); l.Name = "L25 test"; Console.WriteLine("lvl " + l.Id); });
if (Tags.Contains("|col|")) job("col", d => { var l = lvl(d); var i = d.Create.NewFamilyInstance(new XYZ(5, 5, l.Elevation), sym(d, BuiltInCategory.OST_StructuralColumns), l, StructuralType.Column); Console.WriteLine("col " + i.Id); });
if (Tags.Contains("|beam|")) job("beam", d => { var l = lvl(d); var i = d.Create.NewFamilyInstance(Line.CreateBound(new XYZ(0, 0, l.Elevation + 10), new XYZ(10, 0, l.Elevation + 10)), sym(d, BuiltInCategory.OST_StructuralFraming), l, StructuralType.Beam); Console.WriteLine("beam " + i.Id); });
if (Tags.Contains("|sheet|")) job("sheet", d => { var s = ViewSheet.Create(d, ElementId.InvalidElementId); Console.WriteLine("sheet " + s.Id); });
if (Tags.Contains("|view|")) job("view", d => { var vft = new FilteredElementCollector(d).OfClass(typeof(ViewFamilyType)).Cast<ViewFamilyType>().First(v => v.ViewFamily == ViewFamily.FloorPlan); var l = Level.Create(d, 999.0); var v2 = ViewPlan.Create(d, vft.Id, l.Id); Console.WriteLine("view " + v2.Id); });
if (Tags.Contains("|text|")) job("text", d => { var v = new FilteredElementCollector(d).OfClass(typeof(ViewPlan)).Cast<ViewPlan>().First(x => !x.IsTemplate); var tt = new FilteredElementCollector(d).OfClass(typeof(TextNoteType)).First(); var n = TextNote.Create(d, v.Id, new XYZ(1, 1, 0), "c6x witness", tt.Id); Console.WriteLine("text " + n.Id); });
if (Tags.Contains("|grid|")) job("grid", d => { var gr = Grid.Create(d, Line.CreateBound(new XYZ(0, -50, 0), new XYZ(0, 50, 0))); Console.WriteLine("grid " + gr.Id); });
if (Tags.Contains("|gridfar|")) job("gridfar", d => { var gr = Grid.Create(d, Line.CreateBound(new XYZ(8.4, -15, 0), new XYZ(8.4, 15, 0))); Console.WriteLine("gridfar " + gr.Id); });      // c4x-opusadds: rst_basic 2023 mid-bay grid, >= 4.58 ft beyond every column's nearest-intersection distance (no GCSTracker column re-association)
if (Tags.Contains("|gridxy|")) job("gridxy", d => { var gr = Grid.Create(d, Line.CreateBound(new XYZ(@@GX0@@, @@GY0@@, 0), new XYZ(@@GX1@@, @@GY1@@, 0))); Console.WriteLine("gridxy " + gr.Id + " " + gr.Name); });      // c4x-opusadds: line from WIT_GRID=x0,y0,x1,y1 (feet)
if (Tags.Contains("|floor|")) job("floor", d => { var l = lvl(d); var ft = new FilteredElementCollector(d).OfClass(typeof(FloorType)).Cast<FloorType>().First(); var cl = new CurveLoop(); var p = new XYZ[] { new XYZ(0, 0, l.Elevation), new XYZ(10, 0, l.Elevation), new XYZ(10, 8, l.Elevation), new XYZ(0, 8, l.Elevation) }; for (int i = 0; i < 4; i++) cl.Append(Line.CreateBound(p[i], p[(i + 1) % 4])); var f = Floor.Create(d, new System.Collections.Generic.List<CurveLoop> { cl }, ft.Id, l.Id); Console.WriteLine("floor " + f.Id); });
if (Tags.Contains("|flmv|")) job("flmv", d => { var all = new FilteredElementCollector(d).OfClass(typeof(Floor)).Cast<Floor>().ToList(); Console.WriteLine("flmv floors " + all.Count + " pinned " + all.Count(x => x.Pinned) + " grouped " + all.Count(x => x.GroupId != ElementId.InvalidElementId)); foreach (var f in all.Where(x => !x.Pinned && x.GroupId == ElementId.InvalidElementId)) { var b0 = f.get_BoundingBox(null); try { using (var t1 = new Transaction(d, "mv")) { var fo = t1.GetFailureHandlingOptions(); fo.SetFailuresPreprocessor(new MvPre()); fo.SetClearAfterRollback(true); t1.SetFailureHandlingOptions(fo); t1.Start(); ElementTransformUtils.MoveElement(d, f.Id, new XYZ(1, 0, 0)); d.Regenerate(); if (t1.Commit() != TransactionStatus.Committed) { Console.WriteLine("mv " + f.Id + " rolled back"); continue; } } } catch (Exception ex) { Console.WriteLine("flmv " + f.Id + " move threw " + ex.Message); continue; } var b1 = f.get_BoundingBox(null); bool mv = Math.Abs(b1.Min.X - b0.Min.X - 1) < 1e-6; Console.WriteLine("flmv " + f.Id + " bbox0 " + b0.Min + " bbox1 " + b1.Min + " moved=" + mv); if (mv) break; } });
if (Tags.Contains("|romv|")) job("romv", d => { var all = new FilteredElementCollector(d).OfClass(typeof(RoofBase)).Cast<Element>().ToList(); Console.WriteLine("romv count " + all.Count); foreach (var f in all.Where(x => !x.Pinned && x.GroupId == ElementId.InvalidElementId).Take(12)) { var b0 = f.get_BoundingBox(null); if (b0 == null) continue; try { using (var t1 = new Transaction(d, "mv")) { var fo = t1.GetFailureHandlingOptions(); fo.SetFailuresPreprocessor(new MvPre()); fo.SetClearAfterRollback(true); t1.SetFailureHandlingOptions(fo); t1.Start(); ElementTransformUtils.MoveElement(d, f.Id, new XYZ(1, 0, 0)); d.Regenerate(); if (t1.Commit() != TransactionStatus.Committed) { Console.WriteLine("mv " + f.Id + " rolled back"); continue; } } } catch (Exception ex) { Console.WriteLine("romv " + f.Id + " move threw " + ex.Message); continue; } var b1 = f.get_BoundingBox(null); bool mv = Math.Abs(b1.Min.X - b0.Min.X - 1) < 1e-6; Console.WriteLine("romv " + f.Id + " bbox0 " + b0.Min + " bbox1 " + b1.Min + " moved=" + mv); if (mv) break; } });
if (Tags.Contains("|cemv|")) job("cemv", d => { var all = new FilteredElementCollector(d).OfClass(typeof(Ceiling)).Cast<Element>().ToList(); Console.WriteLine("cemv count " + all.Count); foreach (var f in all.Where(x => !x.Pinned && x.GroupId == ElementId.InvalidElementId).Take(12)) { var b0 = f.get_BoundingBox(null); if (b0 == null) continue; try { using (var t1 = new Transaction(d, "mv")) { var fo = t1.GetFailureHandlingOptions(); fo.SetFailuresPreprocessor(new MvPre()); fo.SetClearAfterRollback(true); t1.SetFailureHandlingOptions(fo); t1.Start(); ElementTransformUtils.MoveElement(d, f.Id, new XYZ(1, 0, 0)); d.Regenerate(); if (t1.Commit() != TransactionStatus.Committed) { Console.WriteLine("mv " + f.Id + " rolled back"); continue; } } } catch (Exception ex) { Console.WriteLine("cemv " + f.Id + " move threw " + ex.Message); continue; } var b1 = f.get_BoundingBox(null); bool mv = Math.Abs(b1.Min.X - b0.Min.X - 1) < 1e-6; Console.WriteLine("cemv " + f.Id + " bbox0 " + b0.Min + " bbox1 " + b1.Min + " moved=" + mv); if (mv) break; } });
if (Tags.Contains("|vpmv|")) job("vpmv", d => { var all = new FilteredElementCollector(d).OfClass(typeof(Viewport)).Cast<Viewport>().Where(x => !x.Pinned && x.GroupId == ElementId.InvalidElementId).ToList(); Console.WriteLine("vpmv count " + all.Count); foreach (var v in all.Take(6)) { var c0 = v.GetBoxCenter(); try { using (var t1 = new Transaction(d, "mv")) { var fo = t1.GetFailureHandlingOptions(); fo.SetFailuresPreprocessor(new MvPre()); fo.SetClearAfterRollback(true); t1.SetFailureHandlingOptions(fo); t1.Start(); v.SetBoxCenter(new XYZ(c0.X + 0.1, c0.Y, c0.Z)); d.Regenerate(); if (t1.Commit() != TransactionStatus.Committed) { Console.WriteLine("vpmv " + v.Id + " rolled back"); continue; } } } catch (Exception ex) { Console.WriteLine("vpmv " + v.Id + " threw " + ex.Message); continue; } var c1 = v.GetBoxCenter(); Console.WriteLine("vpmv " + v.Id + " sheet " + v.SheetId + " c0 " + c0 + " c1 " + c1 + " moved=" + (Math.Abs(c1.X - c0.X - 0.1) < 1e-6)); break; } });
Console.WriteLine("done");'''
TAGS = [t for t in os.environ.get('WIT_TAGS', 'A,lvl').split(',') if t]
cs = cs.replace('@@TAGS@@', '|' + '|'.join(TAGS) + '|')
_gxy = [float(v) for v in os.environ.get('WIT_GRID', '0,-50,0,50').split(',')]
for _k, _v in zip(('@@GX0@@', '@@GY0@@', '@@GX1@@', '@@GY1@@'), _gxy): cs = cs.replace(_k, repr(_v))
# c4x-opusadds 2026-11-23: compile only the requested tags' jobs; an unrequested job naming an API missing in that year
# (Floor.Create is 2022+) failed the WHOLE witness compile on Revit 2021 ('Floor' does not contain a definition for 'Create').
import re as _re
def _keep(line):
    m = _re.match(r'if \(Tags\.Contains\("\|([^|]+)\|"\)\)', line)
    return m is None or m.group(1) in TAGS
cs = '\n'.join(l for l in cs.split('\n') if _keep(l))
os.makedirs(out, exist_ok=True)
with guest.vmlock():
    guest.put(base, 'C:/wl/wit_base.rvt'); p = guest.fresh(YEAR)
    o = guest.run_job(YEAR, p, cs, 'witc6x', 5400); print(o[-1500:])
    for n in TAGS:
        for attempt in range(3):      # the first pull of beam.rvt arrived truncated (21.6 of 27.9 MB): retry and validate the CFB
            try:
                dst = '%s/%s.rvt' % (out, n); guest.get('C:/wl/out/w_%s.rvt' % n, dst, 900)
                sys.path.insert(0, os.path.expanduser('~/rvt-research')); import rvt_scan; rvt_scan.load(dst); break
            except Exception as e: print('get/validate fail', n, attempt, repr(e)[:120])
    guest.down(YEAR)
