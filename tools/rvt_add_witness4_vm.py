"""c2x-opusadds 2026-11-26: Revit witnesses for 4-byte ADD replay (tools/rvt_add_replay4.py). In the offline Revit VM (shared guest helper, its
lock), open BASE, do ONE API add per tag in its own transaction, SaveAs C:/wl/out/w_<tag>.rvt; tag 'A' = SaveAs with no change (the replay
base). Only the C# of the requested tags is compiled, so year-specific APIs (Floor.Create / Ceiling.Create 2022+, NewFloor 2020/2021) never
break other tags. usage: WIT_YEAR=2022 WIT_TAGS=A,roof,mat WIT_OUT=dir rvt_add_witness4_vm.py BASE.rvt. Autodesk samples only; VM offline."""
import sys, os
sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab/campaign'))
import guest
YEAR = int(os.environ['WIT_YEAR']); base = sys.argv[1]; out = os.path.expanduser(os.environ['WIT_OUT'])
TAGS = [t for t in os.environ.get('WIT_TAGS', 'A').split(',') if t]
HEAD = r'''using Autodesk.Revit.DB; using Autodesk.Revit.DB.Structure; using Autodesk.Revit.DB.Architecture; using System.Linq; using System.Collections.Generic;
var app = UIApp.Application;
UIApp.DialogBoxShowing += (s1, e1) => { string txt = ""; var te = e1 as Autodesk.Revit.UI.Events.TaskDialogShowingEventArgs; if (te != null) txt = te.Message; var me = e1 as Autodesk.Revit.UI.Events.MessageBoxShowingEventArgs; if (me != null) txt = me.Message; Console.WriteLine("DIALOG " + e1.DialogId + " | " + txt); try { e1.OverrideResult(1); } catch (Exception) { } };      // c2x-opusadds 2026-11-27: w20c: a modal "Autodesk Revit 2020" dialog (OK/Cancel/Expand) blocked even the no-op job A (raised at open, outside any transaction); log and dismiss it like rvt_diff_vm
app.FailuresProcessing += (s0, e0) => { var fa = e0.GetFailuresAccessor(); fa.DeleteAllWarnings(); if (fa.GetSeverity() >= FailureSeverity.Error) { Console.WriteLine("FAILMSG " + string.Join("|", fa.GetFailureMessages().Select(m => m.GetDescriptionText()))); e0.SetProcessingResult(FailureProcessingResult.ProceedWithRollBack); } else e0.SetProcessingResult(FailureProcessingResult.Continue); };      // c2x-opusadds 2026-11-27: an error-severity failure (Revit 2020 rst_basic geometry witnesses) opened a modal dialog that blocked the whole session (w2020b: every tag skipped); roll that job back and log it instead
Action<string, Action<Document>> job = (tag, act) => {
  try {
    var d = app.OpenDocumentFile(@"C:\wl\wit_base.rvt");
    if (act != null) using (var t = new Transaction(d, "x")) { t.Start(); act(d); var st = t.Commit(); Console.WriteLine(tag + " commit " + st); }
    d.SaveAs(@"C:\wl\out\w_" + tag + ".rvt", new SaveAsOptions { OverwriteExistingFile = true });
    d.Close(false); Console.WriteLine("ok " + tag);
  } catch (Exception e) { Console.WriteLine("FAIL " + tag + " " + e.Message); }
};
Func<Document, Level> lvl = d => new FilteredElementCollector(d).OfClass(typeof(Level)).Cast<Level>().OrderBy(l => l.Elevation).First();
Func<Document, ViewPlan> plan = d => new FilteredElementCollector(d).OfClass(typeof(ViewPlan)).Cast<ViewPlan>().First(x => !x.IsTemplate && x.ViewType == ViewType.FloorPlan || !x.IsTemplate && x.ViewType == ViewType.EngineeringPlan);
Func<double, double, double, CurveArray> sq = (x0, y0, s) => { var ca = new CurveArray(); var p = new XYZ[] { new XYZ(x0, y0, 0), new XYZ(x0 + s, y0, 0), new XYZ(x0 + s, y0 + s, 0), new XYZ(x0, y0 + s, 0) }; for (int i = 0; i < 4; i++) ca.Append(Line.CreateBound(p[i], p[(i + 1) % 4])); return ca; };
Func<double, double, double, double, CurveLoop> sqz = (x0, y0, s, z) => { var cl = new CurveLoop(); var p = new XYZ[] { new XYZ(x0, y0, z), new XYZ(x0 + s, y0, z), new XYZ(x0 + s, y0 + s, z), new XYZ(x0, y0 + s, z) }; for (int i = 0; i < 4; i++) cl.Append(Line.CreateBound(p[i], p[(i + 1) % 4])); return cl; };
'''
JOBS = {
 'A': 'job("A", null);',
 'floor20': 'job("floor20", d => { var l = lvl(d); var ft = new FilteredElementCollector(d).OfClass(typeof(FloorType)).Cast<FloorType>().First(); var f = d.Create.NewFloor(sq(0, 0, 10), ft, l, false); Console.WriteLine("floor20 " + f.Id); });',
 'floor': 'job("floor", d => { var l = lvl(d); var ft = new FilteredElementCollector(d).OfClass(typeof(FloorType)).Cast<FloorType>().First(x => !x.IsFoundationSlab); var f = Floor.Create(d, new List<CurveLoop> { sqz(0, 0, 10, l.Elevation) }, ft.Id, l.Id); Console.WriteLine("floor " + f.Id); });',      # c4x-opusadds 11-29: 2022+ floor witness (2025 floor ADD drop, queue 86)
 'floors12': 'job("floors12", d => { var l = lvl(d); var ft = new FilteredElementCollector(d).OfClass(typeof(FloorType)).Cast<FloorType>().First(x => !x.IsFoundationSlab); var R = new double[,] { {0,0,40,26},{50,0,30,20},{100,5,12,12},{0,50,25,8},{40,50,10,30},{70,50,33,17},{110,50,20,40},{0,100,15,15},{30,100,60,10},{100,100,8,22},{120,100,45,45},{0,130,18,9} }; for (int k = 0; k < 12; k++) { var cl = new CurveLoop(); var x0 = R[k,0]; var y0 = R[k,1]; var w = R[k,2]; var h = R[k,3]; var z = l.Elevation; var p = new XYZ[] { new XYZ(x0, y0, z), new XYZ(x0 + w, y0, z), new XYZ(x0 + w, y0 + h, z), new XYZ(x0, y0 + h, z) }; for (int i = 0; i < 4; i++) cl.Append(Line.CreateBound(p[i], p[(i + 1) % 4])); var f = Floor.Create(d, new List<CurveLoop> { cl }, ft.Id, l.Id); Console.WriteLine("floors12 " + k + " " + f.Id); } });',      # c4x-opusadds 11-29: the 12 rects of write-lab fitfloor.py (per-year floorfit)
 'roof': 'job("roof", d => { var l = lvl(d); var rts = new FilteredElementCollector(d).OfClass(typeof(RoofType)).Cast<RoofType>().ToList(); var rt = rts.FirstOrDefault(x => x.Name.StartsWith("Generic")) ?? rts.First(); ModelCurveArray mca = new ModelCurveArray(); var r = d.Create.NewFootPrintRoof(sq(0, 0, 10), l, rt, out mca); Console.WriteLine("roof " + r.Id); });',
 'ceil': 'job("ceil", d => { var l = lvl(d); var ct = new FilteredElementCollector(d).OfClass(typeof(CeilingType)).Cast<CeilingType>().First(); var c = Ceiling.Create(d, new List<CurveLoop> { sqz(0, 0, 10, l.Elevation) }, ct.Id, l.Id); Console.WriteLine("ceil " + c.Id); });',
 'room': 'job("room", d => { var r = d.Create.NewRoom(lvl(d), new UV(3, 3)); Console.WriteLine("room " + r.Id); });',
 'dim': 'job("dim", d => { var gs = new FilteredElementCollector(d).OfClass(typeof(Grid)).Cast<Grid>().Where(g => g.Curve is Line).ToList(); var g0 = gs[0]; var dir = ((Line)g0.Curve).Direction; var g1 = gs.First(g => g.Id != g0.Id && ((Line)g.Curve).Direction.CrossProduct(dir).IsZeroLength()); var ra = new ReferenceArray(); ra.Append(new Reference(g0)); ra.Append(new Reference(g1)); var p0 = g0.Curve.Evaluate(0.5, true); var p1 = g1.Curve.Project(p0).XYZPoint; var dm = d.Create.NewDimension(plan(d), Line.CreateBound(p0, p1), ra); Console.WriteLine("dim " + dm.Id); });',
 'tag': 'job("tag", d => { var v = plan(d); var e = new FilteredElementCollector(d, v.Id).OfCategory(BuiltInCategory.OST_StructuralFraming).WhereElementIsNotElementType().First(); var bb = e.get_BoundingBox(v); var p = (bb.Min + bb.Max) / 2; var tg = IndependentTag.Create(d, v.Id, new Reference(e), false, TagMode.TM_ADDBY_CATEGORY, TagOrientation.Horizontal, new XYZ(p.X, p.Y, 0)); Console.WriteLine("tag " + tg.Id); });',
 'sched': 'job("sched", d => { var s = ViewSchedule.CreateSchedule(d, new ElementId(BuiltInCategory.OST_Walls)); Console.WriteLine("sched " + s.Id); });',
 'vport': 'job("vport", d => { var sh = ViewSheet.Create(d, ElementId.InvalidElementId); var v = new FilteredElementCollector(d).OfClass(typeof(ViewPlan)).Cast<ViewPlan>().First(x => !x.IsTemplate && Viewport.CanAddViewToSheet(d, sh.Id, x.Id)); var vp = Viewport.Create(d, sh.Id, v.Id, new XYZ(1, 1, 0)); Console.WriteLine("vport " + sh.Id + " " + vp.Id + " view " + v.Id); });',
 'fillpat': 'job("fillpat", d => { var fp = FillPatternElement.Create(d, new FillPattern("c2x fill", FillPatternTarget.Drafting, FillPatternHostOrientation.ToView, 0.0, 0.01)); Console.WriteLine("fillpat " + fp.Id); });',
 'linepat': 'job("linepat", d => { var lp = new LinePattern("c2x line"); lp.SetSegments(new List<LinePatternSegment> { new LinePatternSegment(LinePatternSegmentType.Dash, 0.02), new LinePatternSegment(LinePatternSegmentType.Space, 0.01) }); var e = LinePatternElement.Create(d, lp); Console.WriteLine("linepat " + e.Id); });',
 'mat': 'job("mat", d => { var m = Material.Create(d, "c2x material"); Console.WriteLine("mat " + m); });',
 'ttype': 'job("ttype", d => { var t = new FilteredElementCollector(d).OfClass(typeof(TextNoteType)).Cast<TextNoteType>().First(); var n = t.Duplicate("c2x text type"); Console.WriteLine("ttype " + n.Id); });',
 'dtype': 'job("dtype", d => { var t = new FilteredElementCollector(d).OfClass(typeof(DimensionType)).Cast<DimensionType>().First(x => x.StyleType == DimensionStyleType.Linear); var n = t.Duplicate("c2x dim type"); Console.WriteLine("dtype " + n.Id); });',
 'rail': 'job("rail", d => { var rt = new FilteredElementCollector(d).OfClass(typeof(RailingType)).First(); var cl = new CurveLoop(); cl.Append(Line.CreateBound(new XYZ(0, 0, 0), new XYZ(10, 0, 0))); var r = Railing.Create(d, cl, rt.Id, lvl(d).Id); Console.WriteLine("rail " + r.Id); });',
 'beam': 'job("beam", d => { var l = lvl(d); var s = new FilteredElementCollector(d).OfClass(typeof(FamilySymbol)).OfCategory(BuiltInCategory.OST_StructuralFraming).Cast<FamilySymbol>().First(); if (!s.IsActive) s.Activate(); var b = d.Create.NewFamilyInstance(Line.CreateBound(new XYZ(0, 0, l.Elevation), new XYZ(10, 0, l.Elevation)), s, l, StructuralType.Beam); Console.WriteLine("beam " + b.Id); });',
 'pipe': 'job("pipe", d => { var l = lvl(d); var st = new FilteredElementCollector(d).OfClass(typeof(Autodesk.Revit.DB.Plumbing.PipingSystemType)).FirstElementId(); var pt = new FilteredElementCollector(d).OfClass(typeof(Autodesk.Revit.DB.Plumbing.PipeType)).FirstElementId(); var p = Autodesk.Revit.DB.Plumbing.Pipe.Create(d, st, pt, l.Id, new XYZ(0, 0, l.Elevation + 8), new XYZ(10, 0, l.Elevation + 8)); Console.WriteLine("pipe " + p.Id); });',
 'duct': 'job("duct", d => { var l = lvl(d); var st = new FilteredElementCollector(d).OfClass(typeof(Autodesk.Revit.DB.Mechanical.MechanicalSystemType)).FirstElementId(); var dt = new FilteredElementCollector(d).OfClass(typeof(Autodesk.Revit.DB.Mechanical.DuctType)).FirstElementId(); var x = Autodesk.Revit.DB.Mechanical.Duct.Create(d, st, dt, l.Id, new XYZ(0, 0, l.Elevation + 9), new XYZ(10, 0, l.Elevation + 9)); Console.WriteLine("duct " + x.Id); });',
 'win': 'job("win", d => { var w = new FilteredElementCollector(d).OfClass(typeof(Wall)).Cast<Wall>().First(x => x.Location is LocationCurve && x.WallType.Kind == WallKind.Basic); var s = new FilteredElementCollector(d).OfCategory(BuiltInCategory.OST_Windows).OfClass(typeof(FamilySymbol)).Cast<FamilySymbol>().First(); if (!s.IsActive) s.Activate(); var c = ((LocationCurve)w.Location).Curve; var lv = (Level)d.GetElement(w.LevelId); var i = d.Create.NewFamilyInstance(c.Evaluate(0.5, true), s, w, lv, StructuralType.NonStructural); Console.WriteLine("win " + i.Id); });',
}
bad = [t for t in TAGS if t not in JOBS]
if bad: raise SystemExit('unknown tags %s' % bad)
cs = HEAD + '\n'.join(JOBS[t] for t in TAGS) + '\nConsole.WriteLine("done");'
os.makedirs(out, exist_ok=True)
with guest.vmlock():
    guest.put(base, 'C:/wl/wit_base.rvt', 600); p = guest.fresh(YEAR)
    o = guest.run_job(YEAR, p, cs, 'wit4c2x', 5400); print('\n'.join(l[:400] for l in o.splitlines() if l.split(' ', 1)[0] in ('ok', 'FAIL', 'FAILMSG', 'DIALOG', 'done') or ' commit ' in l) or o[-3000:])
    for n in TAGS:
        if ('ok ' + n) not in o: print('skip get', n); continue
        for attempt in range(3):
            try:
                dst = '%s/%s.rvt' % (out, n); guest.get('C:/wl/out/w_%s.rvt' % n, dst, 900)
                sys.path.insert(0, os.path.expanduser('~/rvt-research')); import rvt_scan; rvt_scan.load(dst); break
            except Exception as e: print('get/validate fail', n, attempt, repr(e)[:120])
    guest.down(YEAR)
