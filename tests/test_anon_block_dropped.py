"""an anonymous *U/*E block the model drops because its last INSERT was erased is not a 'block_renamed' difference (found by dwg edit chains, AC1018 seed 11 chains 26 and 69)"""
import types, unittest
from savegate.adapters import _model_dropped_anon


class T(unittest.TestCase):
    def test_cases(self):
        ms = types.SimpleNamespace(blocks={1: '*U12~1', 2: 'Door', 3: '*E4', 4: '*D5'})
        mo = types.SimpleNamespace(blocks={2: 'Door2', 4: '*D5'})
        self.assertTrue(_model_dropped_anon(ms, mo, 1))
        self.assertTrue(_model_dropped_anon(ms, mo, 3))
        self.assertFalse(_model_dropped_anon(ms, mo, 2))      # a named block that vanished stays a finding
        self.assertFalse(_model_dropped_anon(ms, types.SimpleNamespace(blocks={1: '*U12'}), 1))   # still listed: compared by name as before


if __name__ == '__main__': unittest.main()
