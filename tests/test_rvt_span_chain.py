"""A string growth that crosses the 128 KB member cap re-chunks into the NEXT member; the span check judges the two adjacent changed members as one block.
Fails without the fix (member_span on member 3), passes with it; a flip far from the splice in either member, or a change in an undeclared member, is still refused. Synthetic, no real files."""
import sys, types
from savegate.adapters import RvtAdapter

CAP = 1000
def mk(members): return [{'raw': m, 'pos': i, 'end': i + 1} for i, m in enumerate(members)]

def run(src, out, monkeypatch, dm=(3, 4), span=300, dig=None):
    cfb, rvtw, wlpart = (types.ModuleType(n) for n in ('cfb', 'rvtw', 'wlpart'))
    for n, m in (('cfb', cfb), ('rvtw', rvtw), ('wlpart', wlpart)): monkeypatch.setitem(sys.modules, n, m)
    class S:
        def __init__(s, d): s.data = d
    class FakeCFB:
        def __init__(s, b): s.b = b
        def streams(s): return {'Partitions/1': S(s.b)}
    class FakePart:
        table = {}
        def __init__(s, st): s.mem = mk(FakePart.table[st]); s.st = types.SimpleNamespace(payload=b'\0' * 64)
    cfb.CFB = FakeCFB; rvtw.Stream = lambda d: d; wlpart.Partition = FakePart
    FakePart.table = {b'A': src, b'B': out}
    a = object.__new__(RvtAdapter); a._verify_bufs = (b'A', b'B')
    return [b for b in a.extra_checks({'dirty_members': {'Partitions/1': list(dm)}, 'member_span_max': span, **({'member_raw_sha256': dig} if dig else {})}) if b[0] in ('member_span', 'dirty_members', 'member_digest')]

def base():
    body = bytes(range(256)) * 8
    return [b'm0' * 10, b'm1' * 10, b'm2' * 10, body[:CAP], body[:CAP], b'm5' * 10]

def grown(shift):      # 80 bytes inserted near the start of member 3; the overflow moves into member 4
    s = base(); m3 = s[3][:100] + b'X' * 80 + s[3][100:]; m4 = m3[CAP:] + s[4]; return s[:3] + [m3[:CAP], m4] + s[5:]

def test_chain_accepted(monkeypatch): assert run(base(), grown(80), monkeypatch) == []
def test_flip_in_member4_refused(monkeypatch):
    o = grown(80); r = bytearray(o[4]); r[-500] ^= 1; o[4] = bytes(r); assert run(base(), o, monkeypatch)
def test_flip_in_member3_refused(monkeypatch):
    o = grown(80); r = bytearray(o[3]); r[900] ^= 1; o[3] = bytes(r); assert run(base(), o, monkeypatch)
def test_undeclared_member_refused(monkeypatch):
    o = grown(80); o[5] = b'zz' * 10; assert run(base(), o, monkeypatch)

def grown3(n):      # the same insertion cascades through members 3, 4 AND 5 (each re-cut at the cap)
    s = base(); s[5] = bytes(range(256)) * 4 + s[5][:0]; blob = s[3] + s[4] + s[5]; blob = blob[:100] + b'X' * n + blob[100:]
    return s[:3] + [blob[:CAP], blob[CAP:2 * CAP], blob[2 * CAP:]]

def base3():
    s = base(); s[5] = bytes(range(256)) * 4; return s

def test_three_member_cascade_accepted(monkeypatch): assert run(base3(), grown3(80), monkeypatch, dm=(3, 4, 5)) == []
def test_three_member_cascade_flip_refused(monkeypatch):
    o = grown3(80); r = bytearray(o[5]); r[-200] ^= 1; o[5] = bytes(r); assert run(base3(), o, monkeypatch, dm=(3, 4, 5))

import hashlib
def spread():      # one member grows by 80 bytes near the start AND 40 bytes of offset fixups far away (outside the span window), neighbours unchanged
    s = base(); m = bytearray(s[3]); m = bytes(m[:100]) + b'X' * 80 + bytes(m[100:])
    m = bytearray(m); 
    for t in range(800, 840): m[t] ^= 0x5a
    return s, s[:3] + [bytes(m)] + s[4:]
def dg(o): return {'Partitions/1': {'3': hashlib.sha256(o[3]).hexdigest()}}
def test_spread_growth_refused_without_digest(monkeypatch):
    s, o = spread(); assert any(b[0] == 'member_span' for b in run(s, o, monkeypatch, dm=(3,)))
def test_spread_growth_accepted_with_exact_digest(monkeypatch):
    s, o = spread(); assert run(s, o, monkeypatch, dm=(3,), dig=dg(o)) == []
def test_spread_growth_flip_refused_with_digest(monkeypatch):
    s, o = spread(); d = dg(o); f = bytearray(o[3]); f[500] ^= 1; o2 = o[:3] + [bytes(f)] + o[4:]
    assert run(s, o2, monkeypatch, dm=(3,), dig=d) != []
