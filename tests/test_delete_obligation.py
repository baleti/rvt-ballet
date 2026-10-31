"""'must_delete' (string keys, generic core): a deletion the caller explicitly asked for must have happened; the generic diff only sees changed keys, so an object that was not
deleted (identical in both snapshots) used to pass (found by the dwg edit-chain mutation tests, 2026-10-31)"""
import unittest
from savegate import core
from savegate.errors import VerifyFailed


class Fake:
    name = 'fake'
    def snapshot(self, buf): return dict(tuple(x.decode().split('=')) for x in buf.split(b','))
    def validate(self, buf): return 'ok'


class Doc:
    def __init__(self, buf): self.adapter = Fake(); self.buf = buf


class T(unittest.TestCase):
    def test_must_delete(self):
        doc = Doc(b'a=1,b=2,c=3')
        core._verify(doc, b'a=1,c=3', {'deleted': ['b'], 'must_delete': ['b']})
        with self.assertRaises(VerifyFailed) as cm: core._verify(doc, b'a=1,b=2,c=3', {'deleted': ['b'], 'must_delete': ['b']})
        self.assertIn('delete_not_applied', str(cm.exception))
        core._verify(doc, b'a=1,b=2,c=3', {'deleted': ['b']})          # tolerated side effect that did not happen: still fine
        core._verify(doc, b'a=1,b=2,c=3', {})


if __name__ == '__main__': unittest.main()
