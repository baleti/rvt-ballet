"""ADD name guard (tools/rvt_name_guard.require_free, used by level/grid/sheet ADD): names Revit never stores (its forbidden characters
\\ : { } [ ] | ; < > ? ` ~, control characters such as TAB, blank, leading/trailing whitespace) are REFUSED before the file is read.
Before the guard, rvt_add_level_gen4 wrote levels named 'Lv{brace}', 'Lv;semi', 'Lv\\back', ' ' and 'Lv<TAB>tab' (c4x-opusadds g29).
Valid names (non-ASCII, quotes, 70 chars) pass the check and reach the duplicate lookup."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_name_guard as G
class T(unittest.TestCase):
    def test_refused_before_reading(self):
        for nm in ('Lv{brace}', 'Lv;semi', 'Lv\\back', 'A:B', 'x[1]', 'a|b', '<L>', 'q?', 'a`b', 'a~b', ' ', '', 'Lv\ttab', 'L\n2', ' Lead', 'Trail '):
            with self.assertRaises(SystemExit) as c: G.require_free('/nonexistent/never-read.rvt', 'levels', nm)
            self.assertIn('REFUSED', str(c.exception)); self.assertNotIn('cannot read', str(c.exception), nm)
    def test_valid_names_reach_lookup(self):
        for nm in ('Ebene Ü Größe 2', 'L' * 70, 'Lv"quote', 'Level 2.5', 'F.1', "O'Neil"):
            G.require_valid('levels', nm)
            with self.assertRaises(SystemExit) as c: G.require_free('/nonexistent/never-read.rvt', 'levels', nm)
            self.assertIn('cannot read', str(c.exception))
if __name__ == '__main__': unittest.main()
