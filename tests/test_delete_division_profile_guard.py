"""Deleting a Division Profiles FamilyInstance (profile placed by a divided surface) must be refused at EDIT time, like curtain mullions/balusters.
Evidence (c5x-opusyears 2026-11-22, judge1 VM batch j34): Autodesk rst_basic 2021 Division Profiles 1158928 deleted by the research path;
Revit 2021 opened the output clean but REGREW the instance under a new id (1474326, same class/category/hash): the host divided surface owns it,
so a record-level delete is not what Revit's model holds. Fails without the -2008165 entry in edit.CURTAIN_PART_CATS. Autodesk sample only.
Heavy (~3 GB): run alone under systemd-run --user --scope -p MemoryMax=6G."""
import os, sys, glob
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_ENABLE_DELETE'] = '1'
os.environ.pop('RVTBALLET_DELETE_CURTAIN', None)
os.environ['RVTBALLET_DELETE_ANY'] = '1'      # the research override that produced the bad output (the product year gate refuses 2021 FI delete earlier)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import edit

_G = glob.glob(os.path.expanduser('~/rvt-research/corpus/2021/*rst_basic_sample_project.rvt'))


def run():
    buf = open(_G[0], 'rb').read()
    try: edit.apply_full(buf, [edit.validate_op({'op': 'delete', 'eid': 1158928})])
    except edit.EditError as e:
        assert 'division profile' in str(e), str(e)[:300]; print('refused delete 1158928:', str(e)[:120])
    else: raise AssertionError('delete of Division Profiles 1158928 was accepted')
    try: edit.apply_full(buf, [edit.validate_op({'op': 'move', 'eid': 1158928, 'dx': 0.5, 'dy': 0.0, 'dz': 0.0})])
    except edit.EditError as e: print('refused move 1158928:', str(e)[:120])
    else: raise AssertionError('move of Division Profiles 1158928 was accepted')
    print('OK: Division Profiles delete and move refused at edit time')


if __name__ == '__main__':
    if not _G: print('skip: no 2021 rst_basic sample'); sys.exit(0)
    run()
