using Autodesk.Revit.DB;
using System.Text;
// rvt_batch_screen.cs (c3x-opusjudge): ONE job, MANY files. Opens each file listed in __LIST__ (audit open), closes it, appends one row per file
// to C:\wl\out\__TAG___batch.txt at once (a crash loses at most the file in flight). Same open as rvt_judge1.cs SCREEN mode (OpenOptions.Audit = true).
// Row: ROW<TAB>name<TAB>ok|fail<TAB>open_ms<TAB>text   plus DIALOG/FAILURE lines folded into text. Final line: BATCHDONE n.
var app = UIApp.Application;
string outf = @"C:\wl\out\__TAG___batch.txt";
System.IO.Directory.CreateDirectory(@"C:\wl\out");
var cur = new StringBuilder();
EventHandler<Autodesk.Revit.DB.Events.FailuresProcessingEventArgs> fh = (s, e) => { foreach (var m in e.GetFailuresAccessor().GetFailureMessages()) cur.Append("FAILURE " + m.GetSeverity() + " " + m.GetDescriptionText() + "; "); };
app.FailuresProcessing += fh;
EventHandler<Autodesk.Revit.UI.Events.DialogBoxShowingEventArgs> dh = (s, e) => { cur.Append("DIALOG " + e.DialogId + "; "); };
try { UIApp.DialogBoxShowing += dh; } catch {}
int n = 0;
foreach (var line in System.IO.File.ReadAllLines(@"__LIST__")) {
  if (line.Trim().Length == 0) continue;
  var q = line.Split('\t'); string name = q[0], file = q[1].Replace("/", "\\");
  cur.Clear(); var sw = System.Diagnostics.Stopwatch.StartNew(); string st = "ok"; string txt = ""; Document d = null;
  try {
    var oo = new OpenOptions(); oo.Audit = true;
    d = app.OpenDocumentFile(ModelPathUtils.ConvertUserVisiblePathToModelPath(file), oo);
  } catch (Exception ex) { st = "fail"; txt = ex.GetType().Name + ": " + ex.Message.Replace("\r", " ").Replace("\n", " ");
    try { txt += " | EX " + ex.ToString().Replace("\r", " ").Replace("\n", " | ").Substring(0, System.Math.Min(600, ex.ToString().Length)); } catch {} }
  long ms = sw.ElapsedMilliseconds;
  try { if (d != null) d.Close(false); } catch (Exception ex2) { txt += " closeerr " + ex2.Message.Replace("\n", " "); }
  System.IO.File.AppendAllText(outf, "ROW\t" + name + "\t" + st + "\t" + ms + "\t" + (txt + " " + cur.ToString()).Trim() + "\n");
  n++;
}
try { UIApp.DialogBoxShowing -= dh; } catch {}
app.FailuresProcessing -= fh;
System.IO.File.AppendAllText(outf, "BATCHDONE " + n + "\n");
