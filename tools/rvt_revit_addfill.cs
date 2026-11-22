using Autodesk.Revit.DB;
using System.Text;
var app = UIApp.Application;
string file = @"__FILE__".Replace("/", "\\"); string outp = @"__OUT__".Replace("/", "\\");
var log = new StringBuilder();
try {
  var op = new OpenOptions(); op.Audit = false;
  var d = app.OpenDocumentFile(ModelPathUtils.ConvertUserVisiblePathToModelPath(file), op);
  using (var t = new Transaction(d, "add fill")) {
    t.Start();
    var fp = new FillPattern("WL twin pattern", FillPatternTarget.Drafting, FillPatternHostOrientation.ToHost);
    var fg = new FillGrid(); fg.Angle = 0; fg.Origin = new UV(0, 0); fg.Shift = 0; fg.Offset = 0.1;
    fp.SetFillGrids(new FillGrid[] { fg });
    var fe = FillPatternElement.Create(d, fp);
    log.AppendLine("NEWID " + fe.Id.ToString());
    t.Commit();
  }
  var so = new SaveAsOptions(); so.OverwriteExistingFile = true; so.Compact = false;
  d.SaveAs(outp, so);
  d.Close(false);
  log.AppendLine("RESULT ok saved " + outp);
} catch (Exception ex) { log.AppendLine("RESULT fail " + ex.GetType().Name + " " + ex.Message); }
Console.WriteLine(log.ToString());
