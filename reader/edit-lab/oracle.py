"""edit-lab oracle: open an edited .rvt in the offline Revit VM (write-lab guest harness), run a C# readback body, return its output.
usage: python3 oracle.py YEAR FILE TAG BODY.cs [--audit]   (BODY sees Document d; print with Console.WriteLine; lines 'RB ...' are the readback)"""
import sys,os,re,time
WL=os.path.expanduser('~/rvt-research/write-lab'); sys.path.insert(0,WL+'/campaign')
import guest
HEAD='''using Autodesk.Revit.DB; using System.Linq; using System.IO; using System.Text; using System.Collections.Generic;
var app = UIApp.Application; var file = @"__FILE__"; Document d = null;
try { var oo = new OpenOptions(); if (__AUDIT__) oo.Audit = true; d = app.OpenDocumentFile(ModelPathUtils.ConvertUserVisiblePathToModelPath(file), oo); }
catch (Exception ex) { Console.WriteLine("RESULT fail phase=open " + ex.GetType().Name + " " + ex.Message.Replace("\\n"," ")); return; }
Console.WriteLine("RB elements=" + new FilteredElementCollector(d).WhereElementIsNotElementType().GetElementCount() + " types=" + new FilteredElementCollector(d).WhereElementIsElementType().GetElementCount());
Func<long, Element> E = (id) => d.GetElement(new ElementId((long)id));
try {
'''
TAIL='''
} catch (Exception ex) { Console.WriteLine("RESULT fail phase=body " + ex.GetType().Name + " " + ex.Message.Replace("\\n"," ")); d.Close(false); return; }
try { var so = new SaveAsOptions(); so.OverwriteExistingFile = true; Directory.CreateDirectory(@"C:\\wl\\out"); d.SaveAs(@"C:\\wl\\out\\__TAG___resave.rvt", so); Console.WriteLine("RB saveas ok"); } catch (Exception ex) { Console.WriteLine("RESULT fail phase=saveas " + ex.Message.Replace("\\n"," ")); }
d.Close(false); Console.WriteLine("RESULT ok");
'''
def run(year,path,tag,body,audit=False,keep=False):
    with guest.vmlock():
        t0=time.time(); port=guest.fresh(year)
        if not port: return 'RESULT fail no Revit port'
        base=tag+'_'+os.path.basename(path); guest.put(path,'C:/wl/'+base)
        cs=(HEAD+body+TAIL).replace('__FILE__','C:/wl/'+base).replace('__TAG__',tag).replace('__AUDIT__','true' if audit else 'false')
        out=guest.run_job(year,port,cs,tag,900)
        if 'RESULT ok' not in out:
            out+='\nJOURNAL '+guest.journal_tail(year,25)[-1200:]+'\nEVENTS '+guest.events(3)[-600:]
        if keep and 'saveas ok' in out: guest.get('C:/wl/out/%s_resave.rvt'%tag,os.path.abspath('work/%s_resave.rvt'%tag))
        guest.down(year); out+='\nSEC %d'%(time.time()-t0); return out
if __name__=='__main__':
    y,f,tag,b=sys.argv[1:5]; print(run(int(y),os.path.abspath(f),tag,open(b).read(),'--audit' in sys.argv,'--keep' in sys.argv))
