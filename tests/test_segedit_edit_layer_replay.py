"""c4x-opusyears 151: the segment writer (segedit.apply_ops / save_in_place, used directly by the segedit CLI) wrote set_num values that the product
edit layer refuses, because its own set_num only checked the wall-height pid: e.g. a floor 'Height Offset From Level' (Revit VM, Autodesk Snowdon
Structural 2024 floor 621720 0 -> 1.5: the file reads 1.5 but Elevation at Bottom/Top stay at the old geometry). apply_ops now trial-replays the ops
through edit.apply_full like save.add_edit; the product hook passes prechecked=True. Fails before the fix (the SAVE AS copy was written)."""
import os, sys, glob, pytest
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
ST = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/*Snowdon*Structural*.rvt')) or [''])[0]


@pytest.mark.skipif(not os.path.exists(ST), reason='Snowdon Structural 2024 sample absent')
def test_floor_offset_refused_by_segment_writer(tmp_path, monkeypatch):
    monkeypatch.setenv('RVTBALLET_EDIT_BACKEND', 'rvtedit'); monkeypatch.delenv('RVTBALLET_SETNUM_GEOM', raising=False)
    from rvtballet import segedit
    out = tmp_path / 'o.rvt'
    with pytest.raises(segedit.Refused) as e:
        segedit.apply_ops(ST, str(out), [dict(op='set_num', eid=621720, param='Height Offset From Level', kind='Double', value=1.5)])
    assert 'edit layer' in str(e.value) and 'floor' in str(e.value)
    assert not out.exists()
