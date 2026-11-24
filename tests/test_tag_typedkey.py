"""tag labels fall back to the reader's typed keys (pipe 'Fixture Units|Double'; Revit 2024 PDF Snowdon Plumbing P300: '6"ø 2 fu')"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.annot import typed_value


def test_typed_key_fallback():
    vals = {'Fixture Units|Double': 2.0, 'Comments|String': 'x', 'Flow': 0.0}
    assert typed_value(vals, 'Fixture Units') == 2.0 and typed_value(vals, 'Comments') == 'x'
    assert typed_value(vals, 'Missing') is None
    os.environ['RVT_TAG_TYPEDKEY'] = '0'
    try: assert typed_value(vals, 'Fixture Units') is None
    finally: os.environ.pop('RVT_TAG_TYPEDKEY')
