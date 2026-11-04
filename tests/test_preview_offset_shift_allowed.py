import struct
from savegate.adapters import _preview_same_modulo_offsets as ok

def prev(starts, tail=b'\x00' * 40):
    body = b''.join(struct.pack('<BII', c, s, 80) for c, s in zip((1, 6), starts))
    return b'S' * 16 + struct.pack('<I', 0) + bytes([len(starts)]) + body + tail

def test_uniform_shift_allowed():
    assert ok(prev([36343303, 36343383]), prev([34090247, 34090327]))

def test_identical_allowed():
    assert ok(prev([1000, 1080]), prev([1000, 1080]))

def test_non_uniform_shift_refused():
    assert not ok(prev([1000, 1080]), prev([900, 1000 + 5]))

def test_payload_change_refused():
    assert not ok(prev([1000, 1080]), prev([900, 980], tail=b'\x01' + b'\x00' * 39))

def test_size_change_refused():
    assert not ok(prev([1000, 1080]), prev([1000, 1080])[:-1])
