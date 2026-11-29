"""Deleting a curtain wall mullion or panel (FamilyInstance in Curtain Wall Mullions / Curtain Panels) must be refused at EDIT time.
Evidence (c5x-opusyears 2026-11-22, judge1 VM run): Autodesk Arch_Link_Model 2021 mullion 235199 was deleted by the edit backend (research
per-op gate, 06:56 tree, before the 4-byte host-id fix a10bf1b) and the output opened clean, but Revit regrew the two panels and two mullions around the gap (Width/Length/Area changed:
232745, 232746, 235198, 235200), and Revit's own API Delete of the same id fails ('ElementId cannot be deleted'). No 2024+ Autodesk sample
holds curtain wall instances, so the refusal is year-independent.
Current code: the delete is already refused as hosted; an along-wall mullion MOVE was saved (smoke run, old tree) -> the move refusal is what fails without the fix.
Heavy: the 14 MB sample needs ~3.3 GB (run alone, e.g. systemd-run --user --scope -p MemoryMax=6G). Autodesk sample only."""
import os, sys, glob
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_ENABLE_DELETE'] = '1'
os.environ.pop('RVTBALLET_DELETE_CURTAIN', None); os.environ.pop('RVTBALLET_MOVE_CURTAIN', None)
os.environ['RVTBALLET_DELETE_ANY'] = '1'      # the research override that produced the bad 2021 output: the product year gate refuses FI delete on 2021 before any class guard, so without it this test would not reach the guard
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import edit

_G = glob.glob(os.path.expanduser('~/rvt-research/corpus/2021/*Arch_Link_Model.rvt'))
CASES = [(235199, 'curtain wall mullion'), (232745, 'curtain wall panel'), (229766, 'railing baluster')]      # baluster: no host id, so only this guard refuses it (the research path saved it; the 2024 DEFAULT path accepted Snowdon Site balusters)      # Curtain Wall Mullions / Curtain Panels in the 2021 sample (rvt-ballet query elements)


def run():
    buf = open(_G[0], 'rb').read()
    for eid, kind in CASES:
        try:
            edit.apply_full(buf, [edit.validate_op({'op': 'delete', 'eid': eid})])
        except edit.EditError as e:
            assert kind in str(e) or ('curtain' in kind and 'is hosted in a SWall' in str(e)) or (kind == 'railing baluster' and 'baluster/post template instance' in str(e)), (eid, str(e)[:200])      # baluster: refused earlier by the owned-template guard (7416cac) since it is a railing type's template instance      # current code: the hosted guard already refuses it (4-byte host ids read right since a10bf1b); the curtain guard is the backstop under RVTBALLET_DELETE_HOSTED=1
            print('refused', eid, kind); continue
        raise AssertionError('delete of curtain %s %d was accepted' % (kind, eid))
    os.environ['RVTBALLET_DELETE_HOSTED'] = '1'      # hosted guard off: the curtain guard alone must refuse
    try: edit.apply_full(buf, [edit.validate_op({'op': 'delete', 'eid': 235199})])
    except edit.EditError as e: assert 'curtain wall mullion' in str(e), str(e)[:200]; print('refused delete 235199 with the hosted guard off')
    else: raise AssertionError('delete of curtain mullion 235199 accepted with the hosted guard off')
    os.environ.pop('RVTBALLET_DELETE_HOSTED')
    try:
        edit.apply_full(buf, [edit.validate_op({'op': 'move', 'eid': 235199, 'dx': 0.5, 'dy': 0.0, 'dz': 0.0})])      # along the wall: the hosted-move check alone lets it through
    except edit.EditError as e:
        assert 'curtain wall mullion' in str(e) or 'is hosted by SWall' in str(e), str(e)[:200]; print('refused move 235199')      # the hosted-move check (host opening stale) now refuses it first; still refused, nothing written
    else: raise AssertionError('move of curtain mullion 235199 was accepted')
    print('OK: curtain mullion and panel deletes and a mullion move refused at edit time')


if __name__ == '__main__':
    if not _G: print('skip: no 2021 Arch_Link_Model sample'); sys.exit(0)
    run()
