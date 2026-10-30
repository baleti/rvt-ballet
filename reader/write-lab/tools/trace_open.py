#!/usr/bin/env python3
"""trace_open.py YEAR FILE : under the FIFO vm lock: fresh Revit, start the plain-open job in a thread and, meanwhile, poll the guest every ~3 s:
Revit pid/CPU/WS, the add-in /v1/dialog answer, listener presence, journal tail (last non-noise lines). Prints a timeline so the moment and the reason Revit disappears is visible."""
import sys,os,time,threading; WL=os.path.expanduser('~/rvt-research/write-lab'); sys.path.insert(0,WL+'/campaign')
import guest
year=int(sys.argv[1]); f=os.path.abspath(sys.argv[2])
job='''var app = UIApp.Application; UIApp.DialogBoxShowing += (s1, e1) => { try { System.IO.File.AppendAllText(@"C:\\wl\\trace_dialogs.txt", DateTime.Now.ToString("HH:mm:ss.f") + " " + e1.DialogId + " " + e1.GetType().Name + "\r\n"); e1.OverrideResult(1); } catch { } };
app.DocumentClosing += (s2, e2) => { try { System.IO.File.AppendAllText(@"C:\\wl\\trace_dialogs.txt", DateTime.Now.ToString("HH:mm:ss.f") + " DocumentClosing\r\n"); } catch { } };
try { UIApp.ApplicationClosing += (s3, e3) => { System.IO.File.AppendAllText(@"C:\\wl\\trace_dialogs.txt", DateTime.Now.ToString("HH:mm:ss.f") + " ApplicationClosing\r\n"); }; } catch { }
Document d = app.OpenDocumentFile(ModelPathUtils.ConvertUserVisiblePathToModelPath(@"C:\\\\wl\\\\trace.rte"), new OpenOptions());
Console.WriteLine("OPENED " + d.Title + " elems=" + new Autodesk.Revit.DB.FilteredElementCollector(d).WhereElementIsNotElementType().GetElementCount()); d.Close(false);'''
POLL=r'''"dialogs: "+((Get-Content C:\wl\trace_dialogs.txt -ErrorAction SilentlyContinue) -join " | ")
$r=Get-Process Revit -ErrorAction SilentlyContinue | Select -First 1
if($r){"revit "+$r.Id+" cpu "+[int]$r.CPU+" ws "+[int]($r.WS/1MB)+" resp "+$r.Responding}else{"NO REVIT"}
$tok=(Get-Content "$env:APPDATA\revit-ballet\runtime\network\token" -Raw -ErrorAction SilentlyContinue).Trim()
"dialog: "+(curl.exe -sk -m 4 -H "X-Auth-Token: $tok" "https://127.0.0.1:23717/v1/dialog")
$jd="$env:LOCALAPPDATA\Autodesk\Revit\Autodesk Revit __Y__\Journals"; $j=Get-ChildItem $jd -Filter "journal.*.txt" | Sort LastWriteTime -Descending | Select -First 1
"journal "+$j.Name+" "+$j.LastWriteTime.ToString("HH:mm:ss.f")+" "+$j.Length
Get-Content $j.FullName -Tail 120 | ?{$_ -notmatch "Delta VM|GUI Resource|DBG_INFO|^\s*$|^\s*'E "} | Select -Last 3 | %{ "  "+$_.Substring(0,[Math]::Min(150,$_.Length)) }'''.replace('__Y__',str(year))
out={}
with guest.vmlock():
    port=guest.fresh(year); print('port',port,flush=True); guest.put(f,'C:/wl/trace.rte'); guest.script('Remove-Item C:/wl/trace_dialogs.txt -ErrorAction SilentlyContinue; "ok"',30)
    def runit():
        t=time.time(); out['o']=guest.run_job(year,port,job,'trace',200); out['sec']=round(time.time()-t)
    th=threading.Thread(target=runit); th.start(); t0=time.time()
    while th.is_alive() and time.time()-t0<150:
        try: print('--- t+%ds'%(time.time()-t0)); print(guest.script(POLL,40).strip(),flush=True)
        except Exception as e: print('poll error',str(e)[:80],flush=True)
        time.sleep(2)
    th.join(timeout=60); print('JOB',out.get('sec'),(out.get('o') or '')[-200:].replace('\n',' '))
    guest.down(year)
