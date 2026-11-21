"""c6x-rvtwrite item 73: open one .rvt in the offline Revit VM (year via WIT_YEAR) and print every Level (id, name, elevation ft). usage: rvt_level_readback_vm.py FILE. Autodesk samples / synthetic only."""
import sys, os
sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab/campaign'))
import guest
YEAR = int(os.environ.get('WIT_YEAR', '2024')); base = sys.argv[1]
cs = r'''using Autodesk.Revit.DB; using System.Linq;
var app = UIApp.Application;
var d = app.OpenDocumentFile(@"C:\wl\rb_base.rvt");
foreach (var l in new FilteredElementCollector(d).OfClass(typeof(Level)).Cast<Level>().OrderBy(x => x.Elevation)) Console.WriteLine("LVL " + l.Id + " [" + l.Name + "] " + l.Elevation.ToString("F6"));
d.Close(false); Console.WriteLine("done");'''
with guest.vmlock():
    guest.put(base, 'C:/wl/rb_base.rvt'); p = guest.fresh(YEAR)
    o = guest.run_job(YEAR, p, cs, 'lvrb', 1800); print(o[-3000:]); guest.down(YEAR)
