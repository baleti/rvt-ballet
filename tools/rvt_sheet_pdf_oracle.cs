using Autodesk.Revit.DB;
using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
// rvt_sheet_pdf_oracle.cs (c7x-opussheetpub): ONE job, MANY files. For each file in __LIST__: open (no audit), list every ViewSheet
// (id, number, name, title block size, viewports with view id/name/type/scale/box), and export each sheet with Revit's own exporter:
// Revit 2022+ PDFExportOptions (one PDF per sheet, file S<id>.pdf); Revit 2020/2021 have no PDF API, so a 150 dpi PNG per sheet
// (ImageExportOptions, file S<id>.png) is exported instead. Output: C:\wl\out\__TAG__\<name>\sheets.json + S<id>.pdf|png.
// Progress rows go to C:\wl\out\__TAG__\rows.txt at once (a crash loses at most the file in flight). Final line BATCHDONE n.
var app = UIApp.Application;
string root = @"C:\wl\out\__TAG__";
System.IO.Directory.CreateDirectory(root);
string rows = root + @"\rows.txt";
Func<string, string> J = s => s == null ? "null" : "\"" + s.Replace("\\", "\\\\").Replace("\"", "\\\"").Replace("\r", "\\r").Replace("\n", "\\n").Replace("\t", "\\t") + "\"";
Func<double, string> F = v => v.ToString("R", System.Globalization.CultureInfo.InvariantCulture);
Func<XYZ, string> P = p => "[" + F(p.X) + "," + F(p.Y) + "," + F(p.Z) + "]";
var dlg = new StringBuilder();
EventHandler<Autodesk.Revit.UI.Events.DialogBoxShowingEventArgs> dh = (s, e) => { dlg.Append("DIALOG " + e.DialogId + "; "); };
try { UIApp.DialogBoxShowing += dh; } catch {}
int n = 0;
foreach (var line in System.IO.File.ReadAllLines(@"__LIST__")) {
  if (line.Trim().Length == 0) continue;
  var q = line.Split('\t'); string name = q[0], file = q[1].Replace("/", "\\");
  string od = root + "\\" + name; System.IO.Directory.CreateDirectory(od);
  dlg.Clear(); var sw = System.Diagnostics.Stopwatch.StartNew(); Document d = null; string err = "";
  var js = new StringBuilder(); int nexp = 0, nfail = 0;
  try {
    d = app.OpenDocumentFile(ModelPathUtils.ConvertUserVisiblePathToModelPath(file), new OpenOptions());
    long msOpen = sw.ElapsedMilliseconds;
    var sheets = new FilteredElementCollector(d).OfClass(typeof(ViewSheet)).Cast<ViewSheet>().Where(v => !v.IsTemplate).OrderBy(v => v.SheetNumber).ToList();
    var tbs = new FilteredElementCollector(d).OfCategory(BuiltInCategory.OST_TitleBlocks).WhereElementIsNotElementType().ToElements();
    js.Append("{\"file\":" + J(name) + ",\"revit\":" + J(app.VersionNumber + " " + app.VersionBuild) + ",\"open_ms\":" + msOpen + ",\"exporter\":\"__EXPORTER__\",\"sheets\":[");
    bool first = true;
    foreach (var sh in sheets) {
      if (!first) js.Append(","); first = false;
      js.Append("{\"id\":" + sh.Id.IntegerValue + ",\"number\":" + J(sh.SheetNumber) + ",\"name\":" + J(sh.Name) + ",\"placeholder\":" + (sh.IsPlaceholder ? "true" : "false"));
      try { var o = sh.Outline; js.Append(",\"outline\":[" + F(o.Min.U) + "," + F(o.Min.V) + "," + F(o.Max.U) + "," + F(o.Max.V) + "]"); } catch {}
      js.Append(",\"titleblocks\":[");
      bool f2 = true;
      foreach (var tb in tbs.Where(t => t.OwnerViewId == sh.Id)) {
        if (!f2) js.Append(","); f2 = false;
        var bb = tb.get_BoundingBox(sh); var fi = tb as FamilyInstance;
        double w = 0, h = 0; try { w = tb.get_Parameter(BuiltInParameter.SHEET_WIDTH).AsDouble(); h = tb.get_Parameter(BuiltInParameter.SHEET_HEIGHT).AsDouble(); } catch {}
        js.Append("{\"id\":" + tb.Id.IntegerValue + ",\"type\":" + J(fi != null ? fi.Symbol.FamilyName + ":" + fi.Symbol.Name : tb.Name) + ",\"w\":" + F(w) + ",\"h\":" + F(h) + (bb != null ? ",\"min\":" + P(bb.Min) + ",\"max\":" + P(bb.Max) : "") + "}");
      }
      js.Append("],\"viewports\":[");
      f2 = true;
      foreach (var vid in sh.GetAllViewports()) {
        var vp = d.GetElement(vid) as Viewport; if (vp == null) continue; var v = d.GetElement(vp.ViewId) as View;
        if (!f2) js.Append(","); f2 = false;
        js.Append("{\"id\":" + vp.Id.IntegerValue + ",\"view\":" + vp.ViewId.IntegerValue + ",\"vname\":" + J(v != null ? v.Name : null) + ",\"vtype\":" + J(v != null ? v.ViewType.ToString() : null) + ",\"scale\":" + (v != null ? v.Scale : 0));
        try { js.Append(",\"center\":" + P(vp.GetBoxCenter())); var ol = vp.GetBoxOutline(); js.Append(",\"min\":" + P(ol.MinimumPoint) + ",\"max\":" + P(ol.MaximumPoint)); } catch {}
        js.Append("}");
      }
      js.Append("],\"schedules\":[");
      f2 = true;
      foreach (var si in new FilteredElementCollector(d, sh.Id).OfClass(typeof(ScheduleSheetInstance)).Cast<ScheduleSheetInstance>()) {
        if (!f2) js.Append(","); f2 = false; var bb = si.get_BoundingBox(sh);
        js.Append("{\"id\":" + si.Id.IntegerValue + ",\"schedule\":" + si.ScheduleId.IntegerValue + ",\"title_block_part\":" + (si.IsTitleblockRevisionSchedule ? "true" : "false") + (bb != null ? ",\"min\":" + P(bb.Min) + ",\"max\":" + P(bb.Max) : "") + "}");
      }
      js.Append("],\"panel_schedules\":[");
      f2 = true;
      foreach (var pi in new FilteredElementCollector(d, sh.Id).OfClass(typeof(Autodesk.Revit.DB.Electrical.PanelScheduleSheetInstance)).Cast<Autodesk.Revit.DB.Electrical.PanelScheduleSheetInstance>()) {
        if (!f2) js.Append(","); f2 = false; var bb = pi.get_BoundingBox(sh);
        js.Append("{\"id\":" + pi.Id.IntegerValue + ",\"schedule\":" + pi.ScheduleId.IntegerValue + ",\"origin\":" + P(pi.Origin) + (bb != null ? ",\"min\":" + P(bb.Min) + ",\"max\":" + P(bb.Max) : "") + "}");
      }
      js.Append("]");
      var tx = System.Diagnostics.Stopwatch.StartNew(); string xerr = "";
      try {
        var ids = new List<ElementId> { sh.Id };
/*PDF*/
        var po = new PDFExportOptions();
        po.FileName = "S" + sh.Id.IntegerValue; po.Combine = true;
        po.PaperFormat = ExportPaperFormat.Default; po.ZoomType = ZoomType.Zoom; po.ZoomPercentage = 100; po.PaperPlacement = PaperPlacementType.Center;
        po.ColorDepth = ColorDepthType.Color; po.RasterQuality = RasterQualityType.High;
        po.HideCropBoundaries = true; po.HideReferencePlane = true; po.HideScopeBoxes = true; po.HideUnreferencedViewTags = false; po.MaskCoincidentLines = false;
        po.StopOnError = false;
        bool ok = d.Export(od, ids, po);
        if (!ok || !System.IO.File.Exists(od + "\\S" + sh.Id.IntegerValue + ".pdf")) xerr = "export returned " + ok + ", no file";
/*ENDPDF*/
/*IMG*/
        var io = new ImageExportOptions();
        io.ExportRange = ExportRange.SetOfViews; io.SetViewsAndSheets(ids);
        io.FilePath = od + "\\S" + sh.Id.IntegerValue; io.HLRandWFViewsFileType = ImageFileType.PNG; io.ShadowViewsFileType = ImageFileType.PNG;
        io.ImageResolution = ImageResolution.DPI_150; io.ZoomType = ZoomFitType.Zoom; io.Zoom = 100; io.ExportRange = ExportRange.SetOfViews;
        d.ExportImage(io);
        var got = System.IO.Directory.GetFiles(od, "S" + sh.Id.IntegerValue + "*.png");
        if (got.Length == 0) xerr = "no png";
        else if (got[0] != od + "\\S" + sh.Id.IntegerValue + ".png") System.IO.File.Move(got[0], od + "\\S" + sh.Id.IntegerValue + ".png");
/*ENDIMG*/
      } catch (Exception ex) { xerr = ex.GetType().Name + ": " + ex.Message.Replace("\r", " ").Replace("\n", " "); }
      if (xerr == "") nexp++; else nfail++;
      js.Append(",\"export_ms\":" + tx.ElapsedMilliseconds + ",\"export_error\":" + J(xerr == "" ? null : xerr) + "}");
    }
    js.Append("]}");
    System.IO.File.WriteAllText(od + "\\sheets.json", js.ToString(), new UTF8Encoding(false));
  } catch (Exception ex) { err = ex.GetType().Name + ": " + ex.Message.Replace("\r", " ").Replace("\n", " "); }
  try { if (d != null) d.Close(false); } catch (Exception ex2) { err += " closeerr " + ex2.Message.Replace("\n", " "); }
  System.IO.File.AppendAllText(rows, "ROW\t" + name + "\t" + (err == "" ? "ok" : "fail") + "\t" + sw.ElapsedMilliseconds + "\t" + nexp + "\t" + nfail + "\t" + (err + " " + dlg.ToString()).Trim() + "\n");
  n++;
}
try { UIApp.DialogBoxShowing -= dh; } catch {}
System.IO.File.AppendAllText(rows, "BATCHDONE " + n + "\n");
