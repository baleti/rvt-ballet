#!/bin/bash
# regress2.sh : all view/sheet/tag edit ops in ONE save (Structural 2024+2026), verified in the offline Revit VM
# pv existing view on existing sheet | crop (inactive + active view) | vt viewport retype | at new tag | delete sheet S102 + un-place its view | str param
cd ~/rvt-research/edit-lab; C=~/rvt-research/corpus
D24="871873,871874,871875,871876,871877,871878,871889,923305,1027950,1027951,1027952,1027953,1027954,1028003,1028004,1028005,1028006"
D26="871873,871874,871875,871876,871877,871878,871889,923305,1037077,1037078,1037079,1037080,1037081,1037130,1037131,1037132,1037133"
OPS="pv:779995:581543:779980:1.5:1.5 crop:581543:-60:-30:40:30 crop:124194:-50:-20:30:40 vt:779995:765 at:866623:585174:3:2 upl:124186 str:576456:1:REG2"
python3 rvtedit.py $C/2024/43_Snowdon_Towers_Sample_Structural.rvt work/g24.rvt $OPS del:$D24 | tail -1
YEAR=2026 python3 rvtedit.py $C/2026/55_Snowdon_Towers_Sample_Structural.rvt work/g26.rvt $OPS del:$D26 | tail -1
cat > work/g_rb.cs <<'EOS'
var s1 = E(779980) as ViewSheet; Console.WriteLine("RB S102=" + (E(871873)!=null) + " S101 vports=" + s1.GetAllViewports().Count + " sheets=" + new FilteredElementCollector(d).OfClass(typeof(ViewSheet)).GetElementCount());
var v = E(581543) as View; Console.WriteLine("RB L2 on sheet " + v.get_Parameter(BuiltInParameter.VIEWPORT_SHEET_NUMBER).AsString() + " crop=" + v.CropBoxActive + " " + v.CropBox.Min + v.CropBox.Max);
var v2 = E(124194) as View; Console.WriteLine("RB 124194 crop=" + v2.CropBoxActive + " " + v2.CropBox.Min + v2.CropBox.Max);
Console.WriteLine("RB 124186 sheet=" + (E(124186) as View).get_Parameter(BuiltInParameter.VIEWPORT_SHEET_NUMBER)?.AsString());
Console.WriteLine("RB vp779995 type=" + (E(779995) as Viewport).GetTypeId().Value + " tagsOn585174=" + new FilteredElementCollector(d).OfClass(typeof(IndependentTag)).Cast<IndependentTag>().Count(t=>t.GetTaggedLocalElements().Any(z=>z.Id.Value==585174)));
Console.WriteLine("RB mark=" + (E(576456).get_Parameter(BuiltInParameter.ALL_MODEL_MARK)?.AsString()));
EOS
python3 oracle.py 2024 work/g24.rvt g24 work/g_rb.cs --audit | grep -E "RB|RESULT"
python3 oracle.py 2026 work/g26.rvt g26 work/g_rb.cs --audit | grep -E "RB|RESULT"
