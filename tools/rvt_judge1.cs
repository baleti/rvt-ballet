using Autodesk.Revit.DB;
using Autodesk.Revit.DB.Events;
using System.Linq;
using System.Text;
using System.Collections.Generic;
// rvt_judge1.cs (c4x-rvteditopus): ONE open of one file serves the whole Revit judgement that rvt_judge.py needed 3 tools and 4-6 Revit opens for.
// Same checks, same formulas: verify2.cs open (audit, FAILURE/DIALOG capture, curve dump, BBOXNULL, SaveAs + reopen + COMPARE),
// rvt_elemhash_readback.cs (EH hash of every element and type, identical string recipe), rvt_rotation_readback.cs (RB loc / TF lines),
// rvt_param_readback.cs (RB param lines). Everything goes to C:\wl\out\__TAG___j1.txt (the console transport truncates at ~10 KB).
class TwinFailPre : IFailuresPreprocessor { public FailureProcessingResult PreprocessFailures(FailuresAccessor fa) { fa.DeleteAllWarnings(); return FailureProcessingResult.Continue; } }
var app = UIApp.Application;
string file = @"__FILE__".Replace("/", "\\"); string tag = "__TAG__";
var edIds = new HashSet<string>("__EDIDS__".Split(new[] { ',' }, System.StringSplitOptions.RemoveEmptyEntries));
string[] locIds = "__LOCIDS__".Split(new[] { ',' }, System.StringSplitOptions.RemoveEmptyEntries);
string twin = "__TWIN__";      // c8x-rvtjudge: Revit-made twin = apply the expected edit(s) through the API to this (unedited) file before hashing
string[] parItems = "__PARITEMS__".Split(new[] { (char)30 }, System.StringSplitOptions.RemoveEmptyEntries);
System.IO.Directory.CreateDirectory(@"C:\wl\out");
var log = new StringBuilder();
EventHandler<FailuresProcessingEventArgs> fh = (s, e) => { foreach (var m in e.GetFailuresAccessor().GetFailureMessages()) { log.AppendLine("FAILURE " + m.GetSeverity() + " " + m.GetDescriptionText()); try { var fi = m.GetFailingElementIds(); if (fi.Count > 0) log.AppendLine("FAILIDS " + fi.Count + " " + string.Join(",", fi.Take(200).Select(x => x.ToString()))); } catch (System.Exception) { } } };      // c3x-opusdiag 11-29: separate line (not part of the FAILURE verdict regex) naming the failing elements //FAILIDS
app.FailuresProcessing += fh;
string phaseNow = "";
EventHandler<Autodesk.Revit.UI.Events.DialogBoxShowingEventArgs> dh = (s, e) => { log.AppendLine("DIALOG " + e.DialogId); if (phaseNow == "twin") { try { e.OverrideResult(1); } catch {} } };
try { UIApp.DialogBoxShowing += dh; } catch {}
Func<byte[], IEnumerable<byte>> Sha = b => { var t = Type.GetType("System.Security.Cryptography.SHA256, System.Security.Cryptography") ?? Type.GetType("System.Security.Cryptography.SHA256"); var h = t.GetMethod("Create", Type.EmptyTypes).Invoke(null, null); return (byte[])h.GetType().GetMethod("ComputeHash", new[] { typeof(byte[]) }).Invoke(h, new object[] { b }); };
Func<Document, string[]> dump = (d) => {
  var res = new List<string>();
  var all = new FilteredElementCollector(d).WhereElementIsNotElementType().ToList();
  foreach (var g in all.GroupBy(e => e.GetType().Name).OrderBy(g => g.Key)) res.Add("CLASS " + g.Key + " " + g.Count());
  res.Add("TOTAL " + all.Count);
  foreach (var c in all.OfType<CurveElement>()) { var cv = c.GeometryCurve; if (cv == null || !cv.IsBound) continue; var a = cv.GetEndPoint(0); var b = cv.GetEndPoint(1); res.Add("C " + c.Id + " " + c.GetType().Name + " " + a.X.ToString("F6") + " " + a.Y.ToString("F6") + " " + a.Z.ToString("F6") + " " + b.X.ToString("F6") + " " + b.Y.ToString("F6") + " " + b.Z.ToString("F6")); }
  foreach (var w in all.OfType<Wall>()) { var lc = w.Location as LocationCurve; if (lc == null) continue; var cv = lc.Curve; if (cv == null || !cv.IsBound) continue; var a = cv.GetEndPoint(0); var b = cv.GetEndPoint(1); var h = w.get_Parameter(BuiltInParameter.WALL_USER_HEIGHT_PARAM); res.Add("W " + w.Id + " " + a.X.ToString("F6") + " " + a.Y.ToString("F6") + " " + a.Z.ToString("F6") + " " + b.X.ToString("F6") + " " + b.Y.ToString("F6") + " " + b.Z.ToString("F6") + " h=" + (h != null ? h.AsDouble().ToString("F6") : "?") + " lvl=" + w.LevelId); }
  foreach (var l in all.OfType<Level>()) res.Add("L " + l.Id + " " + l.Name + " " + l.Elevation.ToString("F6"));
  foreach (var g in all.OfType<Grid>()) { var cv = g.Curve; if (cv == null || !cv.IsBound) continue; var a = cv.GetEndPoint(0); var b = cv.GetEndPoint(1); res.Add("G " + g.Id + " " + g.Name + " " + a.X.ToString("F6") + " " + a.Y.ToString("F6") + " " + b.X.ToString("F6") + " " + b.Y.ToString("F6")); }
  foreach (var t in all.OfType<TextNote>()) res.Add("T " + t.Id + " " + t.Text);
  foreach (var s in new FilteredElementCollector(d).WhereElementIsElementType().OfType<ElementType>()) res.Add("ET " + s.Id + " " + s.Name);
  return res.ToArray();
};
var outp = new StringBuilder();
string phase = "open"; Document d = null; string[] d1 = null, d2 = null; var sw = System.Diagnostics.Stopwatch.StartNew();
try {
  var oo = new OpenOptions(); oo.Audit = true;
  d = app.OpenDocumentFile(ModelPathUtils.ConvertUserVisiblePathToModelPath(file), oo);
  log.AppendLine("T_OPEN " + sw.ElapsedMilliseconds);
  try { foreach (var w in d.GetWarnings()) log.AppendLine("WARN " + w.GetSeverity() + " " + w.GetDescriptionText().Replace("\r", " ").Replace("\n", " ") + " n=" + w.GetFailingElements().Count + " ids=" + string.Join(",", w.GetFailingElements().Take(50).Select(x => x.ToString()))); log.AppendLine("WARNCOUNT " + d.GetWarnings().Count); } catch (System.Exception we) { log.AppendLine("WARNERR " + we.GetType().Name); }      // c3x-opusjudge: stored warnings (Revit 2018+), independent of FailuresProcessing at open; logged only, not a verdict rule //WARNLINE
  if ("__SCREEN__" == "1") { log.AppendLine("SCREEN open-only"); d.Close(false); d = null; log.AppendLine("T_TOTAL " + sw.ElapsedMilliseconds); log.AppendLine("RESULT ok screen"); }
  else {
  if (twin.Length > 0) {
    phase = "twin"; phaseNow = "twin";
    using (var tr = new Transaction(d, "twin")) { var fo = tr.GetFailureHandlingOptions(); fo.SetFailuresPreprocessor(new TwinFailPre()); fo.SetClearAfterRollback(true); tr.SetFailureHandlingOptions(fo); tr.Start();
      var mvGroups = new Dictionary<string, List<ElementId>>(); var mvDone = new HashSet<string>();      // c4x-opusyears j94: moves with the same vector are ONE Revit move of the set (a wall + its hosted window moved separately double-moves the window: 'not cutting anything')
      foreach (var it0 in twin.Split(new[] { (char)30 }, System.StringSplitOptions.RemoveEmptyEntries)) { var q0 = it0.Split('|'); if (q0[0] != "move") continue; var k0 = q0[2] + "|" + q0[3] + "|" + q0[4]; if (!mvGroups.ContainsKey(k0)) mvGroups[k0] = new List<ElementId>(); mvGroups[k0].Add(new ElementId((__IDT__)long.Parse(q0[1]))); }
      foreach (var it in twin.Split(new[] { (char)30 }, System.StringSplitOptions.RemoveEmptyEntries)) {
        var q = it.Split('|'); var e = d.GetElement(new ElementId((__IDT__)long.Parse(q[1])));
        if (e == null && (q[0] == "delete" || q[0] == "absent")) continue; if (e == null) throw new Exception("twin element missing " + q[1]);      // c3x-opusjudge 2026-11-28: a cascade id already deleted with an earlier delete of the same twin
        if (q[0] == "move") { var k1 = q[2] + "|" + q[3] + "|" + q[4]; if (mvDone.Contains(k1)) continue; mvDone.Add(k1);
          var v1 = new XYZ(double.Parse(q[2], System.Globalization.CultureInfo.InvariantCulture), double.Parse(q[3], System.Globalization.CultureInfo.InvariantCulture), double.Parse(q[4], System.Globalization.CultureInfo.InvariantCulture));
          if (mvGroups[k1].Count == 1) ElementTransformUtils.MoveElement(d, e.Id, v1); else ElementTransformUtils.MoveElements(d, mvGroups[k1], v1); }
        else if (q[0] == "rotate") { var lp0 = e.Location as LocationPoint; if (lp0 == null) throw new Exception("twin rotate needs LocationPoint"); ElementTransformUtils.RotateElement(d, e.Id, Line.CreateBound(lp0.Point, lp0.Point + XYZ.BasisZ), double.Parse(q[2], System.Globalization.CultureInfo.InvariantCulture) * Math.PI / 180.0); }
        else if (q[0] == "resize") { var lcR = e.Location as LocationCurve; var lnR = lcR == null ? null : lcR.Curve as Line; if (lnR == null) throw new Exception("twin resize needs a straight located element"); var a0R = lnR.GetEndPoint(0); var b0R = lnR.GetEndPoint(1); var uR = (b0R - a0R).Normalize(); lcR.Curve = Line.CreateBound(a0R, b0R + uR * double.Parse(q[2], System.Globalization.CultureInfo.InvariantCulture)); }      // c1x-rvtmove 2026-11-30: wall end extension twin (LocationCurve end along the wall)
        else if (q[0] == "delete") { d.Delete(e.Id); }
        else if (q[0] == "param" && q[2] == "Type Name" && (e is ElementType || e is Family)) { e.Name = q[3]; }      /* c4x-opusyears 233: a Family is renamed the same way (Element.Name) */      // c7x-opusyears: the Type Name parameter is read-only in the API; Revit renames a type through Element.Name
        else if (q[0] == "param") { var p0 = e.LookupParameter(q[2]); if (p0 == null || p0.IsReadOnly) { foreach (Parameter pz in e.GetParameters(q[2])) if (!pz.IsReadOnly) { p0 = pz; break; } }      // c4x-opusyears j115: a read-only duplicate name (type Material) hid the writable one
          if ((p0 == null || p0.IsReadOnly) && q[2] == "Material") p0 = e.get_Parameter(BuiltInParameter.MATERIAL_ID_PARAM);
          if (p0 == null || p0.IsReadOnly) throw new Exception("twin parameter unusable " + q[2]);
          bool okp = p0.StorageType == StorageType.Integer ? p0.Set(int.Parse(q[3])) : p0.StorageType == StorageType.Double ? p0.Set(double.Parse(q[3], System.Globalization.CultureInfo.InvariantCulture)) : p0.StorageType == StorageType.String ? p0.Set(q[3]) : p0.StorageType == StorageType.ElementId ? p0.Set(new ElementId((__IDT__)long.Parse(q[3]))) : false;      // c4x-opusyears 120: ElementId (material, element-id type parameters)
          if (!okp) throw new Exception("twin parameter set refused " + q[2]); }
        else if (q[0] == "copyto") { var lpC = e.Location as LocationPoint; var lcC = e.Location as LocationCurve; XYZ fromC = lpC != null ? lpC.Point : (lcC != null ? lcC.Curve.GetEndPoint(0) : null); if (fromC == null) throw new Exception("twin copyto needs a located template"); var toC = new XYZ(double.Parse(q[2], System.Globalization.CultureInfo.InvariantCulture), double.Parse(q[3], System.Globalization.CultureInfo.InvariantCulture), double.Parse(q[4], System.Globalization.CultureInfo.InvariantCulture)); var nC = ElementTransformUtils.CopyElement(d, e.Id, toC - fromC); log.AppendLine("TWINCOPY " + e.Id + " -> " + string.Join(",", nC.Select(x => x.ToString()))); locIds = locIds.Concat(nC.Select(x => x.ToString())).ToArray(); }      // c3x-opusjudge 2026-11-28: ADD twin = Revit copies the template ('like') so its location lands on the expected 'pos'
        else if (q[0] == "place") { var symP = e as FamilySymbol; if (symP == null) throw new Exception("twin place needs a FamilySymbol " + q[1]); if (!symP.IsActive) { symP.Activate(); d.Regenerate(); } var lvP = d.GetElement(new ElementId((__IDT__)long.Parse(q[2]))) as Level; if (lvP == null) throw new Exception("twin place needs a Level " + q[2]); var stP = q.Length > 6 && q[6] == "NonStructural" ? Autodesk.Revit.DB.Structure.StructuralType.NonStructural : Autodesk.Revit.DB.Structure.StructuralType.Column; var fiP = d.Create.NewFamilyInstance(new XYZ(double.Parse(q[3], System.Globalization.CultureInfo.InvariantCulture), double.Parse(q[4], System.Globalization.CultureInfo.InvariantCulture), double.Parse(q[5], System.Globalization.CultureInfo.InvariantCulture)), symP, lvP, stP); log.AppendLine("TWINPLACE " + e.Id + " -> " + fiP.Id); locIds = locIds.Concat(new[] { fiP.Id.ToString() }).ToArray(); }      // c3x-opusjudge 2026-11-28: ADD twin for generated (not cloned) instances: Revit places the same symbol on the same level at 'pos'
        else if (q[0] == "famparam") { var fmF = d.FamilyManager; if (!d.IsFamilyDocument || fmF == null) throw new Exception("twin famparam needs a family document"); FamilyParameter fpF = null; foreach (FamilyParameter z in fmF.GetParameters()) if (z.Definition.Name == q[2]) { if (fpF != null) throw new Exception("twin famparam name ambiguous " + q[2]); fpF = z; } if (fpF == null) throw new Exception("twin famparam missing " + q[2]); fmF.Set(fpF, double.Parse(q[3], System.Globalization.CultureInfo.InvariantCulture)); }      // c6x-opusfams 68: label-driven family parameter twin
        else if (q[0] == "chtype") { e.ChangeTypeId(new ElementId((__IDT__)long.Parse(q[2]))); }      // c4x-opusyears 118: Revit-made change_type twin
        else throw new Exception("twin kind unsupported " + q[0]);
      }
      tr.Commit(); }
    phaseNow = ""; log.AppendLine("TWIN applied");
  }
  phase = "dump1"; d1 = dump(d);
  int bbn = 0; foreach (var c in new FilteredElementCollector(d).OfClass(typeof(CurveElement)).Cast<CurveElement>()) { if (c.get_BoundingBox(null) == null) bbn++; }
  log.AppendLine("BBOXNULL " + bbn);
  phase = "elemhash"; int n = 0;
  foreach (Element e in new FilteredElementCollector(d).WherePasses(new LogicalOrFilter(new ElementIsElementTypeFilter(false), new ElementIsElementTypeFilter(true)))) {
    uint h = 2166136261;
    var sb = new StringBuilder(e.GetType().Name + "|" + e.Name + "|" + e.GroupId + "|");
    try { foreach (Parameter p in e.Parameters.Cast<Parameter>().OrderBy(q => q.Definition.Name).ThenBy(q => q.Id.ToString())) {
      if (p.Definition.Name == "File Path") continue;
      string v = p.StorageType == StorageType.Double ? p.AsDouble().ToString("R") : p.StorageType == StorageType.Integer ? p.AsInteger().ToString() : p.StorageType == StorageType.String ? (p.AsString() ?? "") : p.StorageType == StorageType.ElementId ? p.AsElementId().ToString() : "";
      sb.Append(p.Definition.Name).Append('=').Append(v).Append(';'); } } catch (Exception) { sb.Append("paramerr"); }
    var lp = e.Location as LocationPoint; var lc = e.Location as LocationCurve;
    if (lp != null) sb.Append("LP" + lp.Point.X.ToString("F6") + "," + lp.Point.Y.ToString("F6") + "," + lp.Point.Z.ToString("F6"));
    if (lc != null && lc.Curve != null && lc.Curve.IsBound) sb.Append("LC" + lc.Curve.GetEndPoint(0).X.ToString("F6") + "," + lc.Curve.GetEndPoint(0).Y.ToString("F6") + "," + lc.Curve.GetEndPoint(1).X.ToString("F6") + "," + lc.Curve.GetEndPoint(1).Y.ToString("F6"));
    try { var bb = e.get_BoundingBox(null); if (bb != null) sb.Append("BB" + bb.Min.X.ToString("F4") + "," + bb.Min.Y.ToString("F4") + "," + bb.Min.Z.ToString("F4") + "," + bb.Max.X.ToString("F4") + "," + bb.Max.Y.ToString("F4") + "," + bb.Max.Z.ToString("F4")); } catch (Exception) { sb.Append("BBerr"); }
    var gr = e as Grid; if (gr != null) { try { var gc = gr.Curve; if (gc != null && gc.IsBound) sb.Append("GR" + gc.GetEndPoint(0).X.ToString("F6") + "," + gc.GetEndPoint(0).Y.ToString("F6") + "," + gc.GetEndPoint(1).X.ToString("F6") + "," + gc.GetEndPoint(1).Y.ToString("F6")); } catch (Exception) { sb.Append("GRerr"); } }
    var tn = e as TextNote; if (tn != null) sb.Append("TN" + tn.Coord.X.ToString("F6") + "," + tn.Coord.Y.ToString("F6"));
    foreach (char c in sb.ToString()) { h ^= c; h *= 16777619; }
    outp.AppendLine("EH " + e.Id.ToString() + " " + h.ToString("x8")); n++;
    { string cn = ""; try { cn = e.Category != null ? e.Category.Name : ""; } catch (Exception) { } string fn = ""; try { var fi = e as FamilyInstance; fn = fi != null && fi.Symbol != null ? fi.Symbol.Family.Name : e.Name; } catch (Exception) { }
      outp.AppendLine("EC " + e.Id.ToString() + " " + (e.GetType().Name + "/" + cn + "/" + fn).Replace(" ", "_")); }
    if (edIds.Contains(e.Id.ToString())) outp.AppendLine("ED " + e.Id.ToString() + " " + sb.ToString().Replace("\r", " ").Replace("\n", " "));
  }
  log.AppendLine("COUNT " + n);
  phase = "typeinst";
  foreach (var itT in parItems) { try { var qT = itT.Split('|'); var eT = d.GetElement(new ElementId((__IDT__)long.Parse(qT[0]))) as ElementType; if (eT == null) continue; int kT = 0; foreach (var fT in new FilteredElementCollector(d).WhereElementIsNotElementType().ToElements()) { if (fT.GetTypeId() != eT.Id) continue; outp.AppendLine("TYPEINST " + eT.Id + " " + fT.Id); if (!locIds.Contains(fT.Id.ToString())) locIds = locIds.Concat(new[] { fT.Id.ToString() }).ToArray(); if (++kT >= 20) break; } } catch (Exception) { } }      // c3x-opusjudge 2026-11-28 (215): placed instances of an edited TYPE get BB lines too (type-driven geometry vs the Revit twin)
  phase = "locreadback";
  foreach (var s in locIds) {
    var e = d.GetElement(new ElementId((__IDT__)long.Parse(s)));
    if (e == null) { outp.AppendLine("RB " + s + " missing"); continue; }
    var lp = e.Location as LocationPoint; var lc = e.Location as LocationCurve;
    string loc = lp != null ? lp.Point.X.ToString("F6") + " " + lp.Point.Y.ToString("F6") + " " + lp.Point.Z.ToString("F6") : (lc != null ? lc.Curve.GetEndPoint(0).X.ToString("F6") + " " + lc.Curve.GetEndPoint(0).Y.ToString("F6") + " " + lc.Curve.GetEndPoint(0).Z.ToString("F6") : "noloc");
    if (lp == null && lc == null) { var gr = e as Grid; if (gr != null) { try { var gc = gr.Curve; if (gc != null) loc = gc.GetEndPoint(0).X.ToString("F6") + " " + gc.GetEndPoint(0).Y.ToString("F6") + " " + gc.GetEndPoint(0).Z.ToString("F6"); } catch (Exception) { } } }      // c2x-rvtwrite2: a Grid has no Location and no bbox without a view; its curve start stands in so a grid move can be read back (judge saw noloc and failed every grid move)
    if (lp == null && lc == null) { try { var bbx = e.get_BoundingBox(null); if (bbx != null) loc = bbx.Min.X.ToString("F6") + " " + bbx.Min.Y.ToString("F6") + " " + bbx.Min.Z.ToString("F6"); } catch (Exception) { } }      // no Location (WallSweep, ...): bbox min stands in so a move can be read back
    var tn = e as TextNote; if (tn != null) { loc = tn.Coord.X.ToString("F6") + " " + tn.Coord.Y.ToString("F6") + " " + tn.Coord.Z.ToString("F6"); outp.AppendLine("TT " + s + " " + tn.Text.Replace("\r", "\\r").Replace("\n", "\\n")); }      // c6x: TextNote has no Location; Coord + text for the ADD readback
    var li = e as RevitLinkInstance; string tfrot = null;
    if (lp == null && lc == null && li != null) { var t = li.GetTotalTransform(); loc = t.Origin.X.ToString("F6") + " " + t.Origin.Y.ToString("F6") + " " + t.Origin.Z.ToString("F6"); tfrot = (Math.Atan2(t.BasisX.Y, t.BasisX.X) * 180.0 / Math.PI).ToString("F4"); }
    if (lp == null && lc != null && tfrot == null) { try { var c0 = lc.Curve.GetEndPoint(0); var c1 = lc.Curve.GetEndPoint(1); tfrot = (Math.Atan2(c1.Y - c0.Y, c1.X - c0.X) * 180.0 / Math.PI).ToString("F4"); } catch (Exception) { } }      // c7x-opusmoves: curve-located (wall, beam): rotdeg = plan direction of the location curve, so a rotate expectation can be read back (was '-': every wall rotate FAILed)
    var lvl = e as Level; if (lvl != null && lp == null && lc == null) loc = "0.000000 0.000000 " + lvl.Elevation.ToString("F6");      // c4x-opusyears: a Level has no Location (the bbox fallback gave no usable z): its Elevation is the moved quantity, so a move dz reads back as z (j79 level 205732 false FAIL)
    var vpt = e as Viewport; if (vpt != null && lp == null && lc == null) { try { var bc = vpt.GetBoxCenter(); loc = bc.X.ToString("F6") + " " + bc.Y.ToString("F6") + " " + bc.Z.ToString("F6"); } catch (Exception) { } }      // c7x-opusmoves: a Viewport has no Location and a null model bbox: its box centre on the sheet is the moved quantity
    var mark = e.get_Parameter(BuiltInParameter.ALL_MODEL_MARK);
    var fi2 = e as FamilyInstance; if (fi2 != null) { var tt = fi2.GetTransform(); outp.AppendLine("TF " + s + " X=" + tt.BasisX.X.ToString("F4") + "," + tt.BasisX.Y.ToString("F4") + "," + tt.BasisX.Z.ToString("F4") + " Y=" + tt.BasisY.X.ToString("F4") + "," + tt.BasisY.Y.ToString("F4") + "," + tt.BasisY.Z.ToString("F4") + " Z=" + tt.BasisZ.X.ToString("F4") + "," + tt.BasisZ.Y.ToString("F4") + "," + tt.BasisZ.Z.ToString("F4") + " mirrored=" + fi2.Mirrored + " hand=" + fi2.HandFlipped + " facing=" + fi2.FacingOrientation.X.ToString("F4") + "," + fi2.FacingOrientation.Y.ToString("F4") + "," + fi2.FacingOrientation.Z.ToString("F4")); }
    if (e.Category != null && e.Category.CategoryType == CategoryType.Model) { try { var bbf = e.get_BoundingBox(null); if (bbf != null) outp.AppendLine("BB " + s + " " + bbf.Min.X.ToString("F4") + " " + bbf.Min.Y.ToString("F4") + " " + bbf.Min.Z.ToString("F4") + " " + bbf.Max.X.ToString("F4") + " " + bbf.Max.Y.ToString("F4") + " " + bbf.Max.Z.ToString("F4")); } catch (Exception) { } }      // c3x-opusjudge 2026-11-28: instance bbox, compared with the Revit-made twin (change_type with a stale derived symbol kept the OLD geometry)
    string rot = "-"; try { rot = lp != null ? (lp.Rotation * 180.0 / Math.PI).ToString("F4") : (tfrot ?? "-"); } catch (System.Exception) { rot = tfrot ?? "-"; } outp.AppendLine("RB " + s + " loc=" + loc + " rotdeg=" + rot + " group=" + e.GroupId + " mark=" + (mark != null ? mark.AsString() : "-"));      // c3x-opusjudge: hosted doors/windows throw on LocationPoint.Rotation (Revit 2026): caught per element
  }
  phase = "parreadback";
  foreach (var it in parItems) {
    var parts = it.Split('|'); var e = d.GetElement(new ElementId((__IDT__)long.Parse(parts[0])));
    if (e == null) { outp.AppendLine("RBP " + it + " element missing"); continue; }
    var p = e.LookupParameter(parts[1]);
    if (parts[1] == "Type Name" && e is Family) { string fv = e.Name ?? ""; outp.AppendLine("RBP " + it + " storage=String value=(string, see utf16) shown=-" + " len=" + fv.Length + " utf16=" + string.Join(",", fv.Select(ch => ((int)ch).ToString("X")))); continue; }      /* c4x-opusyears 237: a Family's 'Type Name' parameter is empty (j237); its name is Element.Name, the field the twin sets (same string format as the parameter path) */
    if (p == null) { outp.AppendLine("RBP " + it + " parameter missing"); continue; }
    string v = p.StorageType == StorageType.Double ? p.AsDouble().ToString("R") : p.StorageType == StorageType.Integer ? p.AsInteger().ToString() : p.StorageType == StorageType.String ? "(string, see utf16)" : p.StorageType == StorageType.ElementId ? "eid:" + p.AsElementId().ToString() : p.AsValueString();      // c4x-opusyears 120: the id itself (shown= keeps the display text)
    string sv = p.StorageType == StorageType.String ? (p.AsString() ?? "") : null; string cps = sv != null ? " len=" + sv.Length + " utf16=" + (sv.Length > 200 ? ("LONG allx=" + sv.All(ch => ch == (char)120) + " sha=" + string.Join("", Sha((Encoding.Unicode.GetBytes(sv))).Select(x => x.ToString("x2")))) : string.Join(",", sv.Select(ch => ((int)ch).ToString("X")))) : "";
    outp.AppendLine("RBP " + it + " storage=" + p.StorageType + " value=" + v + " shown=" + (p.StorageType == StorageType.String ? "-" : p.AsValueString()) + cps);
  }
  phase = "saveas";
  string sp = @"C:\wl\out\" + tag + "_j1saved" + System.IO.Path.GetExtension(file);
  d.SaveAs(sp, new SaveAsOptions { OverwriteExistingFile = true });
  d.Close(false); d = null;
  phase = "reopen";
  d = app.OpenDocumentFile(ModelPathUtils.ConvertUserVisiblePathToModelPath(sp), new OpenOptions());
  phase = "dump2"; d2 = dump(d);
  d.Close(false); d = null;
  if ("__KEEP__" != "1") { try { System.IO.File.Delete(sp); } catch {} }
  var s1 = new HashSet<string>(d1); var s2 = new HashSet<string>(d2);
  log.AppendLine("COMPARE only_original=" + d1.Count(x => !s2.Contains(x)) + " only_resaved=" + d2.Count(x => !s1.Contains(x)));
  foreach (var x in d1.Where(x => !s2.Contains(x)).Take(5)) log.AppendLine("  ORIG " + x); foreach (var x in d2.Where(x => !s1.Contains(x)).Take(5)) log.AppendLine("  SAVED " + x);
  log.AppendLine("T_TOTAL " + sw.ElapsedMilliseconds);
  log.AppendLine("RESULT ok");
  }
} catch (Exception ex) { log.AppendLine("RESULT fail phase=" + phase + " " + ex.GetType().Name + ": " + ex.Message.Replace("\r", " ").Replace("\n", " ")); try { if (d != null) d.Close(false); } catch {}
  // c6x-corruptdiag 2026-11-20: capture everything Revit offers on a failed open (full ToString with stack, inner chain, journal tail, Application event log, DetachFromCentral retry)
  try { log.AppendLine("EXFULL " + ex.ToString().Replace("\r", " ").Replace("\n", " | ")); for (var ie = ex.InnerException; ie != null; ie = ie.InnerException) log.AppendLine("EXINNER " + ie.GetType().FullName + ": " + ie.Message.Replace("\r", " ").Replace("\n", " ")); } catch {}
  try { var jd = System.IO.Path.Combine(Environment.GetEnvironmentVariable("LOCALAPPDATA"), "Autodesk", "Revit"); var jf = new System.IO.DirectoryInfo(jd).GetFiles("journal.*.txt", System.IO.SearchOption.AllDirectories).OrderByDescending(x => x.LastWriteTime).FirstOrDefault();
    if (jf != null) { string[] jl; using (var fs = new System.IO.FileStream(jf.FullName, System.IO.FileMode.Open, System.IO.FileAccess.Read, System.IO.FileShare.ReadWrite)) using (var sr = new System.IO.StreamReader(fs)) jl = sr.ReadToEnd().Split('\n'); log.AppendLine("JOURNAL " + jf.Name + " lines=" + jl.Length); foreach (var l in jl.Skip(Math.Max(0, jl.Length - 80))) log.AppendLine("J " + l.TrimEnd()); } } catch (Exception je) { log.AppendLine("JOURNAL unavailable " + je.Message); }
  // EVT (Application event log) capture removed 2026-11-20 c6x-corruptdiag: System.Diagnostics.EventLog does not compile on Revit 2026 (.NET 8) and gave nothing useful on Revit 2024 (licensing/Defender noise only)
  if (phase == "open" && "__SCREEN__" != "1") { try { var o2 = new OpenOptions(); o2.DetachFromCentralOption = DetachFromCentralOption.DetachAndPreserveWorksets; var d3 = app.OpenDocumentFile(ModelPathUtils.ConvertUserVisiblePathToModelPath(file), o2); log.AppendLine("DETACH_RETRY opened"); d3.Close(false); } catch (Exception de) { log.AppendLine("DETACH_RETRY " + de.GetType().Name + ": " + de.Message.Replace("\r", " ").Replace("\n", " ")); } }
}
app.FailuresProcessing -= fh;
try { UIApp.DialogBoxShowing -= dh; } catch {}
System.IO.File.WriteAllText(@"C:\wl\out\" + tag + "_j1.txt", log.ToString() + outp.ToString());
Console.WriteLine(log.ToString());
