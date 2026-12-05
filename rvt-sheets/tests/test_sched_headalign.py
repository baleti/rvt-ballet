"""schedule column headings take the alignment of the body section's heading-row cells (Revit 2022 / 2023 PDFs rme_basic revision schedules)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.schedule import heading_aligns


def _secs(vals):
    cells = [{'m_oTableCellStyle': {'m_horizontalAlignment': v, 'm_oHelper': {'m_horAlignment': 1}}} for v in vals]
    return [{}, {'m_tableCells': [{'m_arrCells': cells}]}]


def test_left_headings():
    assert heading_aligns(_secs([0, 0, 0])) == [0, 0, 0]
    assert heading_aligns(_secs([1, 2, 7])) == [1, 2, 1]
    assert heading_aligns([{}]) == []
