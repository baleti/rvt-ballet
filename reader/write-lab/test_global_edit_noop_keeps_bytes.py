"""wledit.Editor.global_edit: an edit that leaves the decompressed content unchanged must keep the stream's STORED bytes (no re-deflate,
no new padding/slack). Revit 2020 rejected (CorruptModel) a lab ADD whose Global/Latest was only re-stored with identical content; the same
file with the source's stored Latest opened clean (c3x-opusjudge lat20). Autodesk Construction 2026 template; skips without it."""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.expanduser('~/rvt-research/corpus/2026/77_Construction-DefaultMetric.rte')
if not os.path.exists(SRC): print('skip: no sample'); sys.exit(0)
import wledit, cfb
e = wledit.Editor(SRC)
for n in ('Global/Latest', 'Global/ElemTable', 'Global/History'): e.global_edit(n, lambda raw: raw)
d = tempfile.mkdtemp(); out = os.path.join(d, 'o.rte'); e.save(out)
a = cfb.CFB(open(SRC, 'rb').read()).streams(); b = cfb.CFB(open(out, 'rb').read()).streams()
bad = [n for n in ('Global/Latest', 'Global/ElemTable', 'Global/History') if bytes(a[n].data) != bytes(b[n].data)]
assert not bad, 'identity global edit re-stored %s' % bad
os.remove(out); print('ok: identity global edits keep stored bytes')
