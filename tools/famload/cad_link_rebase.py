"""cad_link_rebase.py WITNESS_BASE WITNESS_AFTER TARGET OUT : transplant a Revit-made LINK CAD (DWG) add onto another base (research, c6x-opusfams).
= fam_rebase.py (new element records, ElemTable rows, Global/Latest + ContentDocuments hunks, ids remapped) + the witness's NEW TransmissionData
<ExternalFileReference> entries (ids remapped) appended into TARGET's stream; every other stream byte-identical.
Revit VM judge1 PASS: Autodesk HVAC 2025/2026 and rst_basic 2023 vendor originals + synthetic DWG. Autodesk samples / synthetic only."""
import os, sys, runpy, struct
_g = runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fam_rebase.py'), run_name='fam_rebase')
WB, WA, OUT, lo, hi, delta, C2 = (_g[k] for k in ('WB', 'WA', 'OUT', 'lo', 'hi', 'delta', 'C2'))
import re as _re
def _td(f): return C2.CFB(open(f, 'rb').read()).streams()['TransmissionData'].data
def _tx(d): t = d[4:].decode('utf-16le'); assert struct.unpack_from('<I', d)[0] == len(t); return t
tb, ta, tt = _tx(_td(WB)), _tx(_td(WA)), _tx(_td(OUT))
_ids = lambda t: {int(m.group(1)): m.group(0) for m in _re.finditer(r'<ExternalFileReference><ElementId>(\d+)</ElementId>.*?</ExternalFileReference>', t, _re.S)}
B_, A_ = _ids(tb), _ids(ta); addl = [A_[i] for i in sorted(A_) if i not in B_ and lo <= i <= hi]
if not addl: raise SystemExit('REFUSED: no new TransmissionData entry in the witness id block')
addl = [_re.sub(r'<ElementId>(\d+)</ElementId>', lambda m: '<ElementId>%d</ElementId>' % (int(m.group(1)) + delta), x, count=1) for x in addl]
k = tt.rindex('</TransmissionData>'); t2 = tt[:k] + ''.join(addl) + tt[k:]
C = C2.CFB(open(OUT, 'rb').read()); st = C.streams(); st['TransmissionData'].data = struct.pack('<I', len(t2)) + t2.encode('utf-16le')
C2.write(C, OUT + '.td'); D = C2.CFB(open(OUT + '.td', 'rb').read()).streams()
for kk in st: assert D[kk].data == st[kk].data, kk
os.replace(OUT + '.td', OUT); print('TransmissionData +%d entries' % len(addl), [x[:90] for x in addl])
