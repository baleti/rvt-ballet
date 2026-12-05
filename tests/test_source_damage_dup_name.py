"""c5x-opusupgrade item 104c: a CFB storage holding two entries with the same name (invalid MS-CFB) is read differently by different readers
(write-lab cfb, used by the writer and the damage scan, takes the last one; olefile, used by the reader/segedit, takes the first). An edit could then be
verified against one copy while Revit reads the other. source_damage must refuse it; a clean sample stays clean. 0 of 4699 local files have it except
one fuzz file. Local Autodesk sample (skips without it); fails without the rule (source_damage == [] for the plain-stream duplicate)."""
import os, sys
import pytest
H = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, H)
WL = os.path.expanduser('~/rvt-research/write-lab')
S = os.path.expanduser('~/rvt-research/corpus/2025/74_Construction-DefaultMetric.rte')
if not (os.path.exists(S) and os.path.isdir(WL)): pytest.skip('local Autodesk sample / write-lab absent', allow_module_level=True)
sys.path.insert(0, WL)
import cfb, olefile
from rvtballet import save


def _dup(tmp_path, storage, leaf):
    c = cfb.CFB(open(S, 'rb').read()); full = (storage + '/' if storage else '') + leaf; orig = c.streams()[full].data
    e = cfb.add_stream(c, storage or 0, leaf[:-1] + 'z', orig[:-1] + bytes([orig[-1] ^ 1]))
    nb = (leaf + '\0').encode('utf-16le'); r = bytearray(e.raw); r[:64] = bytes(64); r[:len(nb)] = nb; e.raw = bytes(r); e.name = leaf
    p = str(tmp_path / 'dup.rte'); cfb.write(c, p); return p, orig, full


def test_clean_sample_not_flagged():
    assert not [k for k, _ in save.source_damage(open(S, 'rb').read()) if 'duplicate' in k]


@pytest.mark.parametrize('storage,leaf', [('', 'Contents'), ('Global', 'Latest')])
def test_duplicate_name_refused(tmp_path, storage, leaf):
    p, orig, full = _dup(tmp_path, storage, leaf)
    b = open(p, 'rb').read()
    # the precondition that makes it dangerous: the two readers disagree
    assert (cfb.CFB(b).streams()[full].data == orig) != (olefile.OleFileIO(p).openstream(full).read() == orig)
    assert any(k == 'CFB directory (duplicate name %s)' % leaf for k, _ in save.source_damage(b))
