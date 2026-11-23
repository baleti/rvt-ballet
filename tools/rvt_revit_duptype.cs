using Autodesk.Revit.DB;
using System.Text;
var app = UIApp.Application;
string file = @"__FILE__".Replace("/", "\\"); string outp = @"__OUT__".Replace("/", "\\");
var log = new StringBuilder();
try {
  var op = new OpenOptions(); op.Audit = false;
  bool inplace = "__INPLACE__" == "1";      // incremental Save of a copy: Revit writes only what the edit needs (no SaveAs restructuring)
  if (inplace) { System.IO.File.Copy(file, outp, true); file = outp; }
  var d = app.OpenDocumentFile(ModelPathUtils.ConvertUserVisiblePathToModelPath(file), op);
  using (var t = new Transaction(d, "dup types")) {
    t.Start();
    int k = 0;
    foreach (var s in "__IDS__".Split(',')) {
      if (s.Trim() == "") continue;
      var src = d.GetElement(new ElementId(long.Parse(s.Trim()))) as ElementType;
      if (src == null) { log.AppendLine("NOTYPE " + s); continue; }
      var n = src.Duplicate("WL twin " + (k++));
      log.AppendLine("NEWID " + s + " -> " + n.Id.ToString() + " " + n.GetType().Name);
    }
    t.Commit();
  }
  if (inplace) { d.Save(); }
  else { var so = new SaveAsOptions(); so.OverwriteExistingFile = true; so.Compact = false; d.SaveAs(outp, so); }
  d.Close(false);
  log.AppendLine("RESULT ok saved " + outp);
} catch (Exception ex) { log.AppendLine("RESULT fail " + ex.GetType().Name + " " + ex.Message); }
Console.WriteLine(log.ToString());
