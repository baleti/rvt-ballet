#!/usr/bin/env python3
"""rvt_diff_vm.py YEAR SAMPLE.rvt TAG OPSPEC [--no-fields]   paired experiment in the OFFLINE Revit VM (Autodesk samples / synthetic only).
OPSPEC (one string, ';' separates ops): addsheet:NUMBER:NAME (first title block type) | addtextnote:VIEWID:x:y:TEXT | addwall:x0:y0:x1:y1:height (feet; type/level of first wall) | addroom:x:y (NewRoom on the lowest level) | adddoor:x:y (first door type, hosted in the highest-id wall) | addroof:x0:y0:x1:y1 (footprint roof, highest level) | copy:ID:dx:dy:dz (ElementTransformUtils.CopyElement, feet) | move:ID:dx:dy:dz (feet) | rotatefree:deg (first wall with no hosted family instances, about its midpoint) | typeswapany (first instance with a swappable non-derived sibling type) | rotate:ID:deg (about the instance origin, Z axis) | rotatenew:deg (rotate the highest-id wall about its midpoint; use after addwall) | wallunjoin:WALLID (WallUtils.DisallowWallJoinAtEnd both ends) | wallend:WALLID:dlen (extend the end point along the wall by dlen ft, unjoined walls only) | elev:LEVELID:dz (Level.Elevation += dz, feet) | delete:ID[,ID..] | param:ID:BuiltInParameterName:value (double, internal units)
        | setpv:ID:PARAMNAME:VALUE (set a double/int/string parameter by name on one element) | readelem:ID (log class, category, type id, name, location of any element) | readtag:TAGID (log owner view, tagged host ids and type of an existing tag; use on a legacy-written output) | addtag:TEMPLATETAGID:HOSTID (IndependentTag.Create in the template tag's view, same type, Revit-made tag add for gate comparison) | linkdwgat (as linkdwg, then moved by 12.5,7.25 ft so Trf.m_or is nonzero) | linkdwg (env RVTDIFF_DWG=local.dwg is copied to the guest and linked as a CAD link in the first plan view) | loadfam (env RVTDIFF_RFA=local.rfa, LoadFamily) | linkrvt (env RVTDIFF_RVT=local.rvt, RevitLinkType.Create + instance) | matcreate:NAME | parambind:NAME (shared parameter, instance binding on Walls) | tparamid:ID:NAME:ELEMID | tparamyn:ID (toggle first writable Yes/No param, logs its name) | tparamstr:ID:NAME:TEXT | tparam:ID:NAME:NUM (LookupParameter(NAME).Set, ID may be a type) | type:ID:TYPEID | duptype:TYPEID:NEWNAME (ElementType.Duplicate) | none
Opens SAMPLE with audit, SaveAs BASE (no edit: Revit's own rewrite, the noise floor) and then applies the ops in one transaction and SaveAs AFTER.
Pulls both to work dir (default ~/c2x-diff/TAG/) and prints rvt_diff of  ORIG->BASE (what a plain Revit save changes),  BASE->AFTER (the edit pattern)  and  ORIG->AFTER.
Needs the VM lock (guest.vmlock); one VM instance at a time."""
import os, sys, re, json
sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab/campaign')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guest, rvt_diff

def EXT(f): return os.path.splitext(f)[1] or '.rvt'

def cs_for(ops, tag, file):
    body = []
    for o in [x for x in ops.split(';') if x and x != 'none']:
        p = o.split(':'); k = p[0]
        if k == 'setpv': body.append('{ var e = d.GetElement(new ElementId(%sL)); Parameter pp = null; foreach (Parameter q in e.Parameters) if (q.Definition != null && q.Definition.Name == "%s") pp = q; if (pp == null) log.AppendLine("OP setpv noparam"); else { string bef = pp.AsValueString() ?? pp.AsString(); var idf = pp.Definition as InternalDefinition; long bip = idf == null ? 0 : (long)idf.BuiltInParameter; bool ok = pp.StorageType == StorageType.Double ? pp.Set(double.Parse("%s", System.Globalization.CultureInfo.InvariantCulture)) : pp.StorageType == StorageType.Integer ? pp.Set(int.Parse("%s")) : pp.Set("%s"); log.AppendLine("OP setpv " + e.Id + " " + pp.StorageType + " " + ok + " bip=" + bip + " ro=" + pp.IsReadOnly + " before=" + bef + " after=" + (pp.AsValueString() ?? pp.AsString())); } }' % (p[1], p[2], p[3], p[3], p[3]))
        elif k == 'move': body.append('{ var e = d.GetElement(new ElementId(%sL)); var bb0 = e.get_BoundingBox(null); ElementTransformUtils.MoveElement(d, e.Id, new XYZ(%s, %s, %s)); var bb1 = e.get_BoundingBox(null); log.AppendLine("OP move " + e.Id + " pinned=" + e.Pinned + " bbminx " + (bb0 != null ? bb0.Min.X.ToString("F6") : "null") + " -> " + (bb1 != null ? bb1.Min.X.ToString("F6") : "null")); }' % (p[1], p[2], p[3], p[4]))
        elif k == 'movefloors': body.append('{ foreach (Floor fl in new FilteredElementCollector(d).OfClass(typeof(Floor)).Cast<Floor>().ToList()) { var b0 = fl.get_BoundingBox(null); ElementTransformUtils.MoveElement(d, fl.Id, new XYZ(%s, %s, 0)); d.Regenerate(); var b1 = fl.get_BoundingBox(null); log.AppendLine("OP movefloor " + fl.Id + " pinned=" + fl.Pinned + " bbminx " + (b0 != null ? b0.Min.X.ToString("F6") : "null") + " -> " + (b1 != null ? b1.Min.X.ToString("F6") : "null")); } }' % (p[1], p[2]))
        elif k == 'moveall': body.append('{ foreach (Element el in new FilteredElementCollector(d).OfClass(typeof(%s)).ToList()) { var b0 = el.get_BoundingBox(null); ElementTransformUtils.MoveElement(d, el.Id, new XYZ(%s, %s, 0)); d.Regenerate(); var b1 = el.get_BoundingBox(null); log.AppendLine("OP moveall " + el.Id + " pinned=" + el.Pinned + " bbminx " + (b0 != null ? b0.Min.X.ToString("F6") : "null") + " -> " + (b1 != null ? b1.Min.X.ToString("F6") : "null")); } }' % (p[1], p[2], p[3]))
        elif k == 'movefree': body.append('{ Wall w = null; foreach (Wall c in new FilteredElementCollector(d).OfClass(typeof(Wall)).Cast<Wall>()) { if (c.Location is LocationCurve && ((LocationCurve)c.Location).get_ElementsAtJoin(0).Size == 0 && ((LocationCurve)c.Location).get_ElementsAtJoin(1).Size == 0) { w = c; break; } } if (w == null) throw new Exception("no unhosted wall"); ElementTransformUtils.MoveElement(d, w.Id, new XYZ(%s, %s, %s)); log.AppendLine("OP movefree wall " + w.Id); }' % (p[1], p[2], p[3]))
        elif k == 'movetag': body.append('{ var tg = new FilteredElementCollector(d).OfClass(typeof(IndependentTag)).Cast<IndependentTag>().FirstOrDefault(); if (tg == null) throw new Exception("no tag"); ElementTransformUtils.MoveElement(d, tg.Id, new XYZ(%s, %s, %s)); log.AppendLine("OP movetag " + tg.Id); }' % (p[1], p[2], p[3]))
        elif k == 'rotatefree': body.append('{ Wall w = null; foreach (Wall c in new FilteredElementCollector(d).OfClass(typeof(Wall)).Cast<Wall>()) { if (c.Location is LocationCurve && ((LocationCurve)c.Location).get_ElementsAtJoin(0).Size == 0 && ((LocationCurve)c.Location).get_ElementsAtJoin(1).Size == 0 && !c.GetDependentElements(new ElementClassFilter(typeof(FamilyInstance))).Any()) { w = c; break; } } if (w == null) throw new Exception("no unhosted wall"); var lcr = (LocationCurve)w.Location; var cp2 = lcr.Curve.Evaluate(0.5, true); ElementTransformUtils.RotateElement(d, w.Id, Line.CreateBound(cp2, cp2 + XYZ.BasisZ), %s * Math.PI / 180.0); log.AppendLine("OP rotatefree wall " + w.Id); }' % p[1])
        elif k == 'rotate': body.append('{ var e = d.GetElement(new ElementId(%sL)); var lpt = e.Location as LocationPoint; var gg = e as Grid; XYZ cp = lpt != null ? lpt.Point : (gg != null ? gg.Curve.Evaluate(0.5, true) : ((LocationCurve)e.Location).Curve.Evaluate(0.5, true)); ElementTransformUtils.RotateElement(d, e.Id, Line.CreateBound(cp, cp + XYZ.BasisZ), %s * Math.PI / 180.0); log.AppendLine("OP rotate " + e.Id); }' % (p[1], p[2]))
        elif k == 'wallendfree': body.append('{ var walls = new FilteredElementCollector(d).OfClass(typeof(Wall)).Cast<Wall>().Where(w => w.Location is LocationCurve && ((LocationCurve)w.Location).Curve is Line).ToList(); Wall pick = null; foreach (var w in walls) { var c = ((LocationCurve)w.Location).Curve; bool free = true; foreach (var o in walls) { if (o.Id == w.Id) continue; var oc = ((LocationCurve)o.Location).Curve; for (int i = 0; i < 2; i++) for (int j = 0; j < 2; j++) if (c.GetEndPoint(i).DistanceTo(oc.GetEndPoint(j)) < 0.05) free = false; double dd; } if (free && c.Length > 3) { pick = w; break; } } if (pick == null) { log.AppendLine("OP wallendfree NONE"); } else { var lc = (LocationCurve)pick.Location; var c0 = lc.Curve; XYZ a0 = c0.GetEndPoint(0), b0 = c0.GetEndPoint(1); XYZ u = (b0 - a0).Normalize(); lc.Curve = Line.CreateBound(a0, b0 + u * %s); d.Regenerate(); log.AppendLine("OP wallendfree " + pick.Id + " len0 " + c0.Length + " regen " + ((LocationCurve)pick.Location).Curve.Length); } }' % p[1])
        elif k == 'wallend': body.append('{ var e = d.GetElement(new ElementId(%sL)); var lc = (LocationCurve)e.Location; var c0 = lc.Curve; XYZ a0 = c0.GetEndPoint(0), b0 = c0.GetEndPoint(1); XYZ u = (b0 - a0).Normalize(); lc.Curve = Line.CreateBound(a0, b0 + u * %s); log.AppendLine("OP wallend " + e.Id + " len " + lc.Curve.Length); d.Regenerate(); var bbw = e.get_BoundingBox(null); log.AppendLine("OP wallend2 regen len " + ((LocationCurve)e.Location).Curve.Length + " BBx " + bbw.Min.X + " " + bbw.Max.X); }' % (p[1], p[2]))
        elif k == 'wallendnew': body.append('{ Wall w0 = new FilteredElementCollector(d).OfClass(typeof(Wall)).Cast<Wall>().First(c => c.Location is LocationCurve); var ln = Line.CreateBound(new XYZ(-300, -300, 0), new XYZ(-290, -300, 0)); var nw = Wall.Create(d, ln, w0.WallType.Id, w0.LevelId, 10.0, 0.0, false, false); d.Regenerate(); var lc = (LocationCurve)nw.Location; lc.Curve = Line.CreateBound(new XYZ(-300, -300, 0), new XYZ(-290 + %s, -300, 0)); d.Regenerate(); log.AppendLine("OP wallendnew " + nw.Id + " len " + ((LocationCurve)nw.Location).Curve.Length); }' % p[1])
        elif k == 'addwall': body.append('{ Wall w0 = new FilteredElementCollector(d).OfClass(typeof(Wall)).Cast<Wall>().First(c => c.Location is LocationCurve); var ln = Line.CreateBound(new XYZ(%s, %s, 0), new XYZ(%s, %s, 0)); var nw = Wall.Create(d, ln, w0.WallType.Id, w0.LevelId, %s, 0.0, false, false); log.AppendLine("OP addwall " + nw.Id + " type " + w0.WallType.Id + " level " + w0.LevelId); }' % (p[1], p[2], p[3], p[4], p[5]))
        elif k == 'copy': body.append('{ var cids = ElementTransformUtils.CopyElement(d, new ElementId(%sL), new XYZ(%s, %s, %s)); log.AppendLine("OP copy new ids " + string.Join(",", cids.Select(x => x.ToString()))); }' % (p[1], p[2], p[3], p[4]))
        elif k == 'addwall2': body.append('{ var wt = new FilteredElementCollector(d).OfClass(typeof(WallType)).Cast<WallType>().First(t => t.Kind == WallKind.Basic); var lv = new FilteredElementCollector(d).OfClass(typeof(Level)).Cast<Level>().OrderBy(l => l.Elevation).First(); var ln = Line.CreateBound(new XYZ(%s, %s, 0), new XYZ(%s, %s, 0)); var nw = Wall.Create(d, ln, wt.Id, lv.Id, %s, 0.0, false, false); log.AppendLine("OP addwall2 new id " + nw.Id + " type " + wt.Name + " level " + lv.Name); }' % (p[1], p[2], p[3], p[4], p[5]))
        elif k == 'addsheet': body.append('{ var tbt = new FilteredElementCollector(d).OfCategory(BuiltInCategory.OST_TitleBlocks).WhereElementIsElementType().FirstElementId(); var sh = ViewSheet.Create(d, tbt); sh.SheetNumber = "%s"; sh.Name = "%s"; log.AppendLine("OP addsheet " + sh.Id + " titleblocktype " + tbt); }' % (p[1], p[2]))
        elif k == 'addtextnote': body.append('{ var vw = (View)d.GetElement(new ElementId(%sL)); var tnt = new FilteredElementCollector(d).OfClass(typeof(TextNoteType)).FirstElementId(); var tn = TextNote.Create(d, vw.Id, new XYZ(%s, %s, 0), "%s", tnt); log.AppendLine("OP addtextnote " + tn.Id + " view " + vw.Id); }' % (p[1], p[2], p[3], p[4]))
        elif k == 'moveroom': body.append('{ var rm = new FilteredElementCollector(d).OfCategory(BuiltInCategory.OST_Rooms).WhereElementIsNotElementType().FirstOrDefault(); if (rm == null) throw new Exception("no room"); ElementTransformUtils.MoveElement(d, rm.Id, new XYZ(%s, %s, %s)); log.AppendLine("OP moveroom " + rm.Id); }' % (p[1], p[2], p[3]))
        elif k == 'moveplacedroom': body.append('{ var rm = new FilteredElementCollector(d).OfCategory(BuiltInCategory.OST_Rooms).WhereElementIsNotElementType().Cast<Autodesk.Revit.DB.Architecture.Room>().FirstOrDefault(r => r.Area > 0 && r.Location is LocationPoint); if (rm == null) throw new Exception("no placed room"); var lp0 = ((LocationPoint)rm.Location).Point; ElementTransformUtils.MoveElement(d, rm.Id, new XYZ(%s, %s, %s)); log.AppendLine("OP moveplacedroom " + rm.Id + " area " + rm.Area + " loc " + lp0 + " -> " + ((LocationPoint)rm.Location).Point); }' % (p[1], p[2], p[3]))
        elif k == 'movemep': body.append('{ var mp = new FilteredElementCollector(d).OfCategory(BuiltInCategory.OST_DuctCurves).WhereElementIsNotElementType().FirstOrDefault(); if (mp == null) throw new Exception("no duct"); ElementTransformUtils.MoveElement(d, mp.Id, new XYZ(%s, %s, %s)); log.AppendLine("OP movemep " + mp.Id); }' % (p[1], p[2], p[3]))
        elif k == 'rotatenew': body.append('{ var nw = new FilteredElementCollector(d).OfClass(typeof(Wall)).Cast<Wall>().Where(c => c.Location is LocationCurve).OrderByDescending(c => long.Parse(c.Id.ToString())).First(); var cp = ((LocationCurve)nw.Location).Curve.Evaluate(0.5, true); ElementTransformUtils.RotateElement(d, nw.Id, Line.CreateBound(cp, cp + XYZ.BasisZ), %s * Math.PI / 180.0); log.AppendLine("OP rotatenew " + nw.Id); }' % p[1])
        elif k == 'wallunjoin': body.append('{ var e = (Wall)d.GetElement(new ElementId(%sL)); WallUtils.DisallowWallJoinAtEnd(e, 0); WallUtils.DisallowWallJoinAtEnd(e, 1); log.AppendLine("OP wallunjoin " + e.Id); }' % p[1])
        elif k == 'elev': body.append('{ var lv = (Level)d.GetElement(new ElementId(%sL)); lv.Elevation = lv.Elevation + %s; log.AppendLine("OP elev " + lv.Elevation); }' % (p[1], p[2]))
        elif k == 'readtag': body.append('{ var tg = d.GetElement(new ElementId(%sL)) as IndependentTag; if (tg == null) log.AppendLine("OP readtag MISSING"); else { var ids = tg.GetTaggedLocalElementIds(); var sb = new System.Text.StringBuilder(); foreach (var x in ids) sb.Append(x.ToString() + ","); log.AppendLine("OP readtag " + tg.Id + " view=" + tg.OwnerViewId + " hosts=" + sb + " type=" + tg.GetTypeId()); } }' % p[1])
        elif k == 'listcat': body.append('{ var ids = new FilteredElementCollector(d).OfClass(typeof(FamilyInstance)).Cast<FamilyInstance>().Where(f => f.Category != null && f.Category.Name == "%s").Take(8).Select(f => f.Id.ToString() + "@" + (f.Host != null ? f.Host.Id.ToString() : "-")).ToList(); log.AppendLine("OP listcat %s " + string.Join(",", ids)); }' % (p[1], p[1]))
        elif k == 'readelem': body.append('{ var el = d.GetElement(new ElementId(%sL)); if (el == null) log.AppendLine("OP readelem MISSING"); else { var lc = el.Location as LocationPoint; var cv = el.Location as LocationCurve; string loc = lc != null ? lc.Point.ToString() : (cv != null ? cv.Curve.GetEndPoint(0).ToString() + " end=" + cv.Curve.GetEndPoint(1).ToString() : "none"); log.AppendLine("OP readelem " + el.Id + " class=" + el.GetType().Name + " cat=" + (el.Category != null ? el.Category.Name : "-") + " type=" + el.GetTypeId() + " name=" + el.Name + " loc=" + loc + (el is FamilyInstance ? " host=" + (((FamilyInstance)el).Host != null ? ((FamilyInstance)el).Host.Id.ToString() : "-") : "")); } }' % p[1])
        elif k == 'addtag': body.append('{ var tt = (IndependentTag)d.GetElement(new ElementId(%sL)); var hh = d.GetElement(new ElementId(%sL)); var nt = IndependentTag.Create(d, tt.OwnerViewId, new Reference(hh), false, TagMode.TM_ADDBY_CATEGORY, TagOrientation.Horizontal, (hh.get_BoundingBox((View)d.GetElement(tt.OwnerViewId)) is BoundingBoxXYZ hb ? (hb.Min + hb.Max) / 2 : XYZ.Zero)); nt.ChangeTypeId(tt.GetTypeId()); log.AppendLine("OP addtag new=" + nt.Id + " view=" + tt.OwnerViewId); }' % (p[1], p[2]))
        elif k == 'loadfam': body.append('{ Family lf; var okf = d.LoadFamily("C:/wl/fam.rfa", out lf); log.AppendLine("OP loadfam ok=" + okf + " fam=" + (lf == null ? "null" : lf.Name + " id " + lf.Id)); }')
        elif k == 'linkrvt': body.append('{ var mp = ModelPathUtils.ConvertUserVisiblePathToModelPath("C:/wl/link.rvt"); var lo = new RevitLinkOptions(false); var lr = RevitLinkType.Create(d, mp, lo); var li = RevitLinkInstance.Create(d, lr.ElementId); log.AppendLine("OP linkrvt type " + lr.ElementId + " inst " + li.Id); }')
        elif k == 'pinel': body.append('{ var pe = d.GetElement(new ElementId(%sL)); pe.Pinned = true; log.AppendLine("OP pinel " + pe.Id + " pinned=" + pe.Pinned); }' % p[1])
        elif k == 'linkdwgpin': body.append('{ var vp = new FilteredElementCollector(d).OfClass(typeof(ViewPlan)).Cast<ViewPlan>().First(v => !v.IsTemplate); var io = new DWGImportOptions(); io.Placement = ImportPlacement.Origin; ElementId lid; var okl = d.Link("C:/wl/link.dwg", io, vp, out lid); if (okl) { var le = d.GetElement(lid); le.Pinned = true; } log.AppendLine("OP linkdwgpin ok=" + okl + " new id " + lid + " pinned=" + (okl ? d.GetElement(lid).Pinned.ToString() : "-")); }')
        elif k == 'linkdwg': body.append('{ var vp = new FilteredElementCollector(d).OfClass(typeof(ViewPlan)).Cast<ViewPlan>().First(v => !v.IsTemplate); var io = new DWGImportOptions(); io.Placement = ImportPlacement.Origin; ElementId lid; var okl = d.Link("C:/wl/link.dwg", io, vp, out lid); log.AppendLine("OP linkdwg ok=" + okl + " new id " + lid); }')
        elif k == 'linkdwgat': body.append('{ var vp = new FilteredElementCollector(d).OfClass(typeof(ViewPlan)).Cast<ViewPlan>().First(v => !v.IsTemplate); var io = new DWGImportOptions(); io.Placement = ImportPlacement.Origin; ElementId lid; var okl = d.Link("C:/wl/link.dwg", io, vp, out lid); if (okl) { var le = d.GetElement(lid); if (le.Pinned) le.Pinned = false; ElementTransformUtils.MoveElement(d, lid, new XYZ(12.5, 7.25, 0)); } log.AppendLine("OP linkdwgat ok=" + okl + " new id " + lid); }')
        elif k == 'delete': body.append('{ var del = d.Delete(new List<ElementId>(new long[]{%s}.Select(x => new ElementId(x)))); log.AppendLine("OP delete cascade=" + string.Join(",", del.Select(x => x.ToString()))); }' % p[1])
        elif k == 'param': body.append('{ var e = d.GetElement(new ElementId(%sL)); var pr = e.get_Parameter(BuiltInParameter.%s); pr.Set(%s); log.AppendLine("OP param " + pr.Definition.Name); }' % (p[1], p[2], p[3]))
        elif k == 'tparam': body.append('{ var e = d.GetElement(new ElementId(%sL)); var pr = e.LookupParameter("%s"); if (pr == null) throw new Exception("no param"); if (%s) pr.Set((double)%s); else pr.Set((int)%s); log.AppendLine("OP tparam " + pr.Definition.Name + " = " + (pr.StorageType == StorageType.Double ? pr.AsDouble().ToString("R") : pr.AsInteger().ToString())); }' % (p[1], p[2], 'true', p[3], p[3]))
        elif k == 'tparamyn': body.append('{ var e = d.GetElement(new ElementId(%sL)); Parameter yn = null; if (e == null) { foreach (Element et in new FilteredElementCollector(d).WhereElementIsElementType()) { foreach (Parameter c in et.Parameters) { if (c.IsReadOnly || c.StorageType != StorageType.Integer) continue; if (c.Definition.GetDataType() != SpecTypeId.Boolean.YesNo) continue; yn = c; e = et; break; } if (yn != null) break; } log.AppendLine("SCAN picked type " + (e == null ? 0 : e.Id.Value)); } else { foreach (Parameter c in e.Parameters) { if (c.IsReadOnly || c.StorageType != StorageType.Integer) continue; if (c.Definition.GetDataType() != SpecTypeId.Boolean.YesNo) continue; yn = c; break; } } if (yn == null) throw new Exception("no yes/no param"); int before = yn.AsInteger(); yn.Set(before == 0 ? 1 : 0); log.AppendLine("OP tparamyn " + yn.Definition.Name + " " + before + " => " + yn.AsInteger()); }' % (p[1],))
        elif k == 'tparamstr': body.append('{ var e = d.GetElement(new ElementId(%sL)); var pr = e.LookupParameter("%s"); if (pr == null) throw new Exception("no param"); pr.Set("%s"); log.AppendLine("OP tparamstr " + pr.Definition.Name); }' % (p[1], p[2], p[3]))
        elif k == 'matcreate': body.append('{ var mid = Material.Create(d, "%s"); log.AppendLine("OP matcreate new id " + mid); }' % p[1])
        elif k == 'tparamid': body.append('{ var e = d.GetElement(new ElementId(%sL)); var pr = e.LookupParameter("%s"); if (pr == null) throw new Exception("no param"); pr.Set(new ElementId(%sL)); log.AppendLine("OP tparamid " + pr.Definition.Name + " = " + pr.AsElementId()); }' % (p[1], p[2], p[3]))
        elif k == 'type': body.append('{ var e = d.GetElement(new ElementId(%sL)); e.ChangeTypeId(new ElementId(%sL)); log.AppendLine("OP type"); }' % (p[1], p[2]))
        elif k == 'typeswapany': body.append('{ bool done = false; foreach (FamilyInstance e in new FilteredElementCollector(d).OfClass(typeof(FamilyInstance)).Cast<FamilyInstance>()) { if (done) break; if (e.Symbol == null || e.Symbol.Family == null) continue; var old = e.Symbol.Id; foreach (var sid in e.Symbol.Family.GetFamilySymbolIds()) { if (sid == old || !e.IsValidType(sid)) continue; try { using (var st = new SubTransaction(d)) { st.Start(); e.ChangeTypeId(sid); st.Commit(); } log.AppendLine("OP typeswap " + e.Id + " " + old + " -> " + sid); done = true; break; } catch (Exception) { } } } if (!done) throw new Exception("no swappable instance"); }')
        elif k == 'typeswap': body.append('{ var e = (FamilyInstance)d.GetElement(new ElementId(%sL)); var fam = e.Symbol.Family; ElementId pick = null; foreach (var sid in fam.GetFamilySymbolIds()) { if (sid != e.Symbol.Id && e.IsValidType(sid)) { pick = sid; break; } } if (pick == null) throw new Exception("no valid sibling type"); var old = e.Symbol.Id; e.ChangeTypeId(pick); log.AppendLine("OP typeswap " + e.Id + " " + old + " -> " + pick); }' % p[1])
        elif k == 'duptype': body.append('{ var e = (ElementType)d.GetElement(new ElementId(%sL)); var nt = e.Duplicate("%s"); log.AppendLine("OP duptype new id " + nt.Id); }' % (p[1], p[2]))
        elif k == 'addroom': body.append('{ var lv = new FilteredElementCollector(d).OfClass(typeof(Level)).Cast<Level>().OrderBy(l => l.Elevation).First(); d.Regenerate(); var rm = d.Create.NewRoom(lv, new UV(%s, %s)); d.Regenerate(); log.AppendLine("OP addroom new id " + rm.Id + " area " + rm.Area + " level " + lv.Name); }' % (p[1], p[2]))      # c3x-opusjudge: Revit-made room (placed if enclosed by walls) as a delete base
        elif k == 'adddoor': body.append('{ var sym = new FilteredElementCollector(d).OfClass(typeof(FamilySymbol)).OfCategory(BuiltInCategory.OST_Doors).Cast<FamilySymbol>().FirstOrDefault(); if (sym == null) throw new Exception("no door type loaded"); if (!sym.IsActive) sym.Activate(); var host = new FilteredElementCollector(d).OfClass(typeof(Wall)).Cast<Wall>().OrderByDescending(w => w.Id.Value).First(); var lv = (Level)d.GetElement(host.LevelId); var nd = d.Create.NewFamilyInstance(new XYZ(%s, %s, lv.Elevation), sym, host, lv, Autodesk.Revit.DB.Structure.StructuralType.NonStructural); log.AppendLine("OP adddoor new id " + nd.Id + " symbol " + sym.Id + " host " + host.Id); }' % (p[1], p[2]))      # door in the highest-id wall (use after addwall2)
        elif k == 'addroof': body.append('{ var lv = new FilteredElementCollector(d).OfClass(typeof(Level)).Cast<Level>().OrderByDescending(l => l.Elevation).First(); var rt = new FilteredElementCollector(d).OfClass(typeof(RoofType)).Cast<RoofType>().First(); var ca = new CurveArray(); XYZ[] q = { new XYZ(%s, %s, lv.Elevation), new XYZ(%s, %s, lv.Elevation), new XYZ(%s, %s, lv.Elevation), new XYZ(%s, %s, lv.Elevation) }; for (int i = 0; i < 4; i++) ca.Append(Line.CreateBound(q[i], q[(i + 1) %% 4])); ModelCurveArray mca = new ModelCurveArray(); var rf = d.Create.NewFootPrintRoof(ca, lv, rt, out mca); log.AppendLine("OP addroof new id " + rf.Id + " type " + rt.Name + " level " + lv.Name); }' % (p[1], p[2], p[3], p[2], p[3], p[4], p[1], p[4]))      # c3x-opusjudge: flat footprint roof x0:y0:x1:y1 on the highest level (delete base)
        elif k == 'addlevel': body.append('{ var nl = Level.Create(d, %s); log.AppendLine("OP addlevel new id " + nl.Id); }' % p[1])
        elif k == 'addgrid': body.append('{ var ng = Grid.Create(d, Line.CreateBound(new XYZ(%s, %s, 0), new XYZ(%s, %s, 0))); log.AppendLine("OP addgrid new id " + ng.Id); }' % (p[1], p[2], p[3], p[4]))
        elif k == 'addcol': body.append('{ var sym = new FilteredElementCollector(d).OfClass(typeof(FamilySymbol)).OfCategory(BuiltInCategory.OST_StructuralColumns).Cast<FamilySymbol>().First(); if (!sym.IsActive) sym.Activate(); var lv = new FilteredElementCollector(d).OfClass(typeof(Level)).Cast<Level>().OrderBy(l => l.Elevation).First(); var nc = d.Create.NewFamilyInstance(new XYZ(%s, %s, lv.Elevation), sym, lv, Autodesk.Revit.DB.Structure.StructuralType.Column); log.AppendLine("OP addcol new id " + nc.Id + " symbol " + sym.Id); }' % (p[1], p[2]))
        elif k == 'parambind': body.append('{ var app = d.Application; var fn = System.IO.Path.Combine(System.IO.Path.GetTempPath(), "c1xsp.txt"); System.IO.File.WriteAllText(fn, ""); app.SharedParametersFilename = fn; var df = app.OpenSharedParameterFile(); var grp = df.Groups.Create("C1XGRP"); var def = grp.Definitions.Create(new ExternalDefinitionCreationOptions("%s", %s)); var cs = app.Create.NewCategorySet(); cs.Insert(d.Settings.Categories.get_Item(BuiltInCategory.OST_Walls)); bool ok = d.ParameterBindings.Insert(def, app.Create.NewInstanceBinding(cs), GroupTypeId.Data); log.AppendLine("OP parambind " + ok); }' % (p[1], {'yesno': 'SpecTypeId.Boolean.YesNo', 'int': 'SpecTypeId.Int.Integer'}.get(p[2] if len(p) > 2 else '', 'SpecTypeId.String.Text')))
        elif k == 'workshare': pass      # handled at SaveAs time: BASE is saved as a workshared central model
        else: raise SystemExit('unknown op ' + o)
    return '''using Autodesk.Revit.DB;
using System.Linq;
using System.Text;
using System.IO;
using System.Collections.Generic;
var app = UIApp.Application; var log = new StringBuilder();
EventHandler<Autodesk.Revit.DB.Events.FailuresProcessingEventArgs> fh = (s, e) => { var fa = e.GetFailuresAccessor(); bool hasErr = false; foreach (var m in fa.GetFailureMessages()) { log.AppendLine("FAILURE " + m.GetSeverity() + " " + m.GetDescriptionText()); if (m.GetSeverity() == FailureSeverity.Warning) fa.DeleteWarning(m); else hasErr = true; } if (hasErr) e.SetProcessingResult(FailureProcessingResult.ProceedWithRollBack); };
app.FailuresProcessing += fh;
EventHandler<Autodesk.Revit.UI.Events.DialogBoxShowingEventArgs> dh = (s, e) => { string txt = ""; var te = e as Autodesk.Revit.UI.Events.TaskDialogShowingEventArgs; if (te != null) { txt = te.Message; } var me = e as Autodesk.Revit.UI.Events.MessageBoxShowingEventArgs; if (me != null) { txt = me.Message; } log.AppendLine("DIALOG " + e.DialogId + " | " + txt); try { e.OverrideResult(1); } catch (Exception) { } };
UIApp.DialogBoxShowing += dh;
try {
  var op = new OpenOptions(); op.Audit = true;
  var d = app.OpenDocumentFile(ModelPathUtils.ConvertUserVisiblePathToModelPath(@"%(f)s"), op);
  Directory.CreateDirectory(@"C:\\wl\\out");
  var so = new SaveAsOptions(); so.OverwriteExistingFile = true;
  %(ws)s
  %(saveb)s
  using (var t = new Transaction(d, "rvtdiff")) { t.Start();
    %(b)s
    var cst = t.Commit(); log.AppendLine("OP commit " + cst); }
  %(savea)s
} catch (Exception ex) { log.AppendLine("RESULT fail " + ex.Message.Replace("\\n", " ")); log.AppendLine("EXTRACE " + ex.GetType().Name + " " + (ex.StackTrace ?? "").Replace("\\n", " | ")); }
Console.WriteLine(log.ToString());
''' % {'f': file.replace('\\', '\\\\'), 't': tag, 'ext': os.path.splitext(file)[1] or '.rvt', 'b': '\n    '.join(body), **save_lines(tag, os.path.splitext(file)[1] or '.rvt'), 'ws': ('if (!d.IsWorkshared) d.EnableWorksharing("Shared Levels and Grids", "Workset1"); var wso = new WorksharingSaveAsOptions(); wso.SaveAsCentral = true; so.SetWorksharingOptions(wso); log.AppendLine("WORKSHARING central requested");' if 'workshare' in ops.split(';') else '')}

def save_lines(tag, ext):
    """RVTDIFF_INPLACE=1 (c1x-opusjudge 2026-11-22): no SaveAs at all; the ops are committed and the OPENED guest copy is saved INCREMENTALLY
    (Document.Save, what a user's Ctrl+S does), then copied to the out dir as AFTER. SaveAs compacts every partition into one, so only an
    incremental save shows where Revit itself writes new elements in a multi-partition original. BASE is the untouched source (copied host side)."""
    sa = 'd.SaveAs(@"C:\\wl\\out\\%s_%%s%s", so); log.AppendLine("SAVED %%s");' % (tag, ext)
    if os.environ.get('RVTDIFF_INPLACE') == '1':
        return {'saveb': 'log.AppendLine("INPLACE no base SaveAs");',
                'savea': 'd.Save(); string pth = d.PathName; d.Close(false); File.Copy(pth, @"C:\\wl\\out\\%s_after%s", true); log.AppendLine("SAVED after (incremental Save of " + pth + ")");' % (tag, ext)}
    return {'saveb': sa % ('base', 'base'), 'savea': sa % ('after', 'after') + ' d.Close(false);'}

def one(year, port, src, tag, ops):
    rem = 'C:/wl/diff_%s_src%s' % (tag, os.path.splitext(src)[1] or '.rvt')
    guest.put(src, rem)
    if 'loadfam' in ops: guest.put(os.environ['RVTDIFF_RFA'], 'C:/wl/fam.rfa')
    if 'linkrvt' in ops: guest.put(os.environ['RVTDIFF_RVT'], 'C:/wl/link.rvt')
    if 'linkdwg' in ops or 'linkdwgat' in ops or 'linkdwgpin' in ops: guest.put(os.environ['RVTDIFF_DWG'], 'C:/wl/link.dwg')
    cs = cs_for(ops, tag, rem)
    if year < 2024: cs = re.sub(r'new ElementId\((\d+)L\)', r'new ElementId(\1)', cs)  # ElementId(long) only exists from Revit 2024
    out = guest.run_job(year, port, cs, 'diff_' + tag, int(os.environ.get('RVTDIFF_TIMEOUT', '900')))
    print('[%s]' % tag, '\n'.join(l for l in out.replace('\r', '').splitlines() if l.startswith(('OP', 'SAVED', 'FAILURE', 'RESULT', 'EXTRACE'))), flush=True)
    if not any(l.startswith(('OP', 'SAVED', 'FAILURE', 'RESULT', 'EXTRACE')) for l in out.splitlines()): print('[%s] RAW guest output (no OP/SAVED/RESULT lines):' % tag, out[-1500:].replace('\r', ''), flush=True)
    if not any(l.startswith(('OP', 'SAVED', 'FAILURE', 'RESULT', 'EXTRACE')) for l in out.splitlines()):
      try: print('[%s] JOURNAL tail (dialog text hunt):' % tag, guest.journal_tail(year, 80).replace('\r', '')[-3500:], flush=True)
      except Exception as e: print('[%s] journal_tail failed %r' % (tag, e), flush=True)
    wd = os.path.expanduser('~/c2x-diff/%s' % tag); os.makedirs(wd, exist_ok=True)
    if os.environ.get('RVTDIFF_INPLACE') == '1':
        import shutil; shutil.copyfile(src, os.path.join(wd, 'base' + EXT(src)))
        ok = 'SAVED after' in out and _pull(guest, tag, 'after', src, wd)
    else: ok = 'SAVED after' in out and all(_pull(guest, tag, k, src, wd) for k in ('base', 'after'))
    return ok, wd

def _pull(guest, tag, k, src, wd):
    # a stalled lane gcp pull can leave a truncated file (seen 2026-11-19: 35.7 of 52.6 MB); accept a pull only if the compound file parses, else retry once
    dst = os.path.join(wd, '%s%s' % (k, EXT(src)))
    for attempt in (1, 2):
        if guest.get('C:/wl/out/%s_%s%s' % (tag, k, EXT(src)), dst, int(os.environ.get('RVTDIFF_GET_TIMEOUT', '1200'))):
            try:
                import cfb; cfb.CFB(open(dst, 'rb').read()).streams(); return True
            except Exception as e: print('[%s] pulled %s is not a valid compound file (%r), attempt %d' % (tag, k, e, attempt), flush=True)
    return False

def report(src, wd, nf):
    for n, (x, y) in {'ORIG->BASE': (src, wd + '/base' + EXT(src)), 'BASE->AFTER': (wd + '/base' + EXT(src), wd + '/after' + EXT(src)), 'ORIG->AFTER': (src, wd + '/after' + EXT(src))}.items():
        rep = rvt_diff.diff(x, y, not nf); json.dump(rep, open(wd + '/' + n.replace('->', '_') + '.json', 'w'), indent=1, default=str)
        print('=====', wd, n); print(rvt_diff.pretty(rep), flush=True)

def main():
    """BATCH: rvt_diff_vm.py --batch FILE  (lines: YEAR SAMPLE TAG OPSPEC; one VM lock for the whole file, fresh Revit per line; diffs run after the VM is released)"""
    nf = '--no-fields' in sys.argv
    if '--batch' in sys.argv:
        jobs = [l.split(None, 3) for l in open(sys.argv[sys.argv.index('--batch') + 1]) if l.strip() and not l.startswith('#')]
        done = []
        with guest.vmlock():
            for y, src, tag, ops in jobs:
                y = int(y); src = os.path.abspath(os.path.expanduser(src)); port = guest.fresh(y)
                if not port: print('[%s] no Revit port' % tag); continue
                try: ok, wd = one(y, port, src, tag, ops.strip())
                finally: guest.down(y)
                if ok: done.append((src, wd))
                else: print('[%s] experiment failed' % tag)
        for src, wd in done: report(src, wd, nf)
        return
    a = [x for x in sys.argv[1:] if not x.startswith('--')]; year, src, tag, ops = int(a[0]), os.path.abspath(a[1]), a[2], a[3]
    with guest.vmlock():
        port = guest.fresh(year)
        if not port: raise SystemExit('no Revit port')
        try: ok, wd = one(year, port, src, tag, ops)
        finally: guest.down(year)
    if not ok: raise SystemExit('experiment failed')
    report(src, wd, nf)

if __name__ == '__main__': main()
