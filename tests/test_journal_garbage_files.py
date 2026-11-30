import os
from savegate import journal

def test_unfinished_survives_garbage(tmp_path):
    d = tmp_path
    (d / 'a.jsonl').write_bytes(b'\xff\xea\x00garbage\n')
    (d / 'b.jsonl').write_bytes(b'')
    os.makedirs(d / 'c.jsonl')
    (d / 'd.jsonl').write_text('{"kind": "open"}\n')
    got = journal.unfinished(str(d))
    assert [os.path.basename(p) for p, _ in got] == ['d.jsonl']
