#!/usr/bin/env python3
"""mini_open.py YEAR FILE... : fresh Revit, plain OpenDocumentFile (dialogs auto-OK) per file, prints OPENED/FAIL per file (no dump/SaveAs); bisect tool for 'hang/crash' protocol failures"""
import sys,os; WL=os.path.expanduser('~/rvt-research/write-lab'); sys.path.insert(0,WL+'/campaign')
import guest
job='''var app = UIApp.Application; UIApp.DialogBoxShowing += (s1, e1) => { try { e1.OverrideResult(1); } catch { } };
Document d = app.OpenDocumentFile(ModelPathUtils.ConvertUserVisiblePathToModelPath(@"__F__"), new OpenOptions());
Console.WriteLine("OPENED " + d.Title + " elems=" + new Autodesk.Revit.DB.FilteredElementCollector(d).WhereElementIsNotElementType().GetElementCount()); d.Close(false);'''
year=int(sys.argv[1])
with guest.vmlock():
    for i,f in enumerate(sys.argv[2:]):
        n='mo%d'%i; p=guest.fresh(year); guest.put(os.path.abspath(f),'C:/wl/%s.rte'%n)
        o=guest.run_job(year,p,job.replace('__F__','C:\\\\wl\\\\%s.rte'%n),'op_'+n,200)
        print(os.path.basename(f), 'OPENED' if 'OPENED' in o else 'FAIL', (o.strip().splitlines() or [''])[-1][:100],flush=True)
    guest.down(year)
