// projload.cs - open an existing project, count elements per class, LoadFamily every .rfa of __DIR__, SaveAs the project, reopen, recount. __DIR__ guest folder (rfa files + proj.rvt), __TAG__
using Autodesk.Revit.DB; using System.Linq; using System.IO; using System.Text; using System.Collections.Generic;
var app = UIApp.Application; var dir = @"__DIR__"; var outd = @"C:\wl\out\__TAG__"; Directory.CreateDirectory(outd);
var sb = new StringBuilder(); var dlgs = new List<string>();
UIApp.DialogBoxShowing += (sender, e) => { var t = e as Autodesk.Revit.UI.Events.TaskDialogShowingEventArgs; if (t != null) { dlgs.Add("DIALOG\t" + t.DialogId + "\t" + (t.Message ?? "").Replace("\n", " ")); try { t.OverrideResult(1); } catch { } } };
Func<Document, SortedDictionary<string, int>> cnt = (d) => { var m = new SortedDictionary<string, int>(); foreach (var e in new FilteredElementCollector(d).WhereElementIsNotElementType()) { string k = "I:" + e.GetType().Name + "/" + (e.Category != null ? e.Category.Name : "-"); m[k] = m.ContainsKey(k) ? m[k] + 1 : 1; } foreach (var e in new FilteredElementCollector(d).WhereElementIsElementType()) { string k = "T:" + e.GetType().Name; m[k] = m.ContainsKey(k) ? m[k] + 1 : 1; } return m; };
try {
  var d = app.OpenDocumentFile(Path.Combine(dir, "proj.rvt")); var before = cnt(d); sb.AppendLine("OPEN\tclasses=" + before.Count + "\telements=" + before.Where(x => x.Key[0] == 'I').Sum(x => x.Value));
  int ok = 0, tot = 0;
  foreach (var path in Directory.GetFiles(dir, "*.rfa").OrderBy(x => x)) { tot++; try { Family lf; bool r = false; using (var tx = new Transaction(d, "load")) { tx.Start(); try { r = d.LoadFamily(path, new Opt(), out lf); } catch (Exception e1) { sb.AppendLine("LOADEX\t" + Path.GetFileName(path) + "\t" + e1.Message.Split((char)10)[0]); } tx.Commit(); } if (r) ok++; else sb.AppendLine("LOADFALSE\t" + Path.GetFileName(path)); } catch (Exception e2) { sb.AppendLine("LOADFAIL\t" + Path.GetFileName(path) + "\t" + e2.Message.Split((char)10)[0]); } }
  sb.AppendLine("LOADED\t" + ok + "/" + tot);
  var mid = cnt(d); string pp = Path.Combine(outd, "after.rvt"); d.SaveAs(pp, new SaveAsOptions { OverwriteExistingFile = true }); d.Close(false);
  var d2 = app.OpenDocumentFile(pp); var after = cnt(d2); d2.Close(false);
  int bad = 0; foreach (var k in mid.Keys.Union(after.Keys).Union(before.Keys)) { int b = before.ContainsKey(k) ? before[k] : 0, m = mid.ContainsKey(k) ? mid[k] : 0, a = after.ContainsKey(k) ? after[k] : 0; if (m != a) { bad++; sb.AppendLine("SAVEDIFF\t" + k + "\tmid=" + m + "\tafter=" + a); } else if (b != a) sb.AppendLine("LOADDELTA\t" + k + "\tbefore=" + b + "\tafter=" + a); }
  int instBad = 0; foreach (var k in before.Keys.Where(x => x[0] == 'I')) { int b = before[k], a = after.ContainsKey(k) ? after[k] : 0; if (a != b) { instBad++; sb.AppendLine("INSTCHANGED\t" + k + "\t" + b + "->" + a); } }
  sb.AppendLine("SUMMARY\tsavediffs=" + bad + "\tinstance_class_changes_vs_original=" + instBad);
} catch (Exception ex) { sb.AppendLine("FAIL\t" + ex.GetType().Name + ": " + ex.Message.Split((char)10)[0]); }
foreach (var dl in dlgs) sb.AppendLine(dl); File.WriteAllText(Path.Combine(outd, "projload.tsv"), sb.ToString(), new UTF8Encoding(false)); Console.WriteLine("DONE");
class Opt : IFamilyLoadOptions { public bool OnFamilyFound(bool inUse, out bool overwriteParameterValues) { overwriteParameterValues = true; return true; } public bool OnSharedFamilyFound(Family sharedFamily, bool inUse, out FamilySource source, out bool overwriteParameterValues) { source = FamilySource.Family; overwriteParameterValues = true; return true; } }
