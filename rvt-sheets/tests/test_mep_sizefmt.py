"""MEP curve sizes in tags use the project's Duct / Pipe Size units (Snowdon HVAC 2024 M101: Revit '6"ø', ours printed '0.5ø')"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import units


class F:
    """stand-in for the reader: one UnitsElem with a 2022+ format map (values as in Snowdon Towers HVAC)"""
    def __init__(self):
        def e(k, unit, acc):
            return {'first': {'m_typeId': k}, 'second': {'m_symbolTypeId': {'m_typeId': 'autodesk.unit.symbol:inchDoubleQuote-1.0.1'},
                    'm_unitTypeId': {'m_typeId': 'autodesk.unit.unit:%s-1.0.0' % unit}, 'm_accuracy': acc}}
        self.r = {'fields': {'m_units': {'m_formatOptionsMap': [e('autodesk.spec.aec:length-1.0.0', 'feetFractionalInches', 1 / 384),
                  e('autodesk.spec.aec.hvac:ductSize-1.0.0', 'fractionalInches', 1.0), e('autodesk.spec.aec.piping:pipeSize-1.0.0', 'fractionalInches', 0.125)]}}}
    def recs(self, cls): return [self.r] if cls == 'UnitsElem' else []


def test_duct_diameter_inches():
    f = F(); fm = units.mep_size_format(f, 'RbsFlexDuctCurve')
    assert fm and units.fmt_length(0.5, fm) == '6"'


def test_pipe_fraction():
    fm = units.mep_size_format(F(), 'RbsPipeCurve')
    assert units.fmt_length(1.5 / 12, fm) == '1 1/2"'


def test_not_mep():
    assert units.mep_size_format(F(), 'Wall') is None
