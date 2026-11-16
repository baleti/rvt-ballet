"""c1x-rvtread item 184: last FAT entry of a stream chain flipped to free/FAT-sector must be flagged by source_damage (was accepted, damage 0). Autodesk sample, skipped if absent."""
import os, glob, struct, pytest
from savegate import adapters
F = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/69_*.rte')) or [None])[0]
@pytest.mark.skipif(not F, reason='no corpus sample')
def test_chain_end_flip_flagged():
    import olefile
    raw = open(F, 'rb').read(); o = olefile.OleFileIO(F); ss = o.sectorsize
    nfat = struct.unpack_from('<I', raw, 44)[0]; fats = [struct.unpack_from('<I', raw, 76 + 4 * i)[0] for i in range(nfat)]
    A = adapters.RvtAdapter()
    assert not [d for d in A.source_damage(raw) if 'ENDOFCHAIN' in d]
    for p in [('Formats', 'Latest'), ('Global', 'ElemTable')]:
        e = o.direntries[o._find('/'.join(p))]; s = e.isectStart; last = s
        while s < 0xfffffffa: last = s; s = o.fat[s]
        for val in (0xffffffff, 0xfffffffd):
            b = bytearray(raw); struct.pack_into('<I', b, (fats[last // (ss // 4)] + 1) * ss + 4 * (last % (ss // 4)), val)
            assert [d for d in A.source_damage(bytes(b)) if 'ENDOFCHAIN' in d]

@pytest.mark.skipif(not F, reason='no corpus sample')
def test_mini_chain_end_flip_flagged():
    import olefile
    raw = open(F, 'rb').read(); o = olefile.OleFileIO(F); ss = o.sectorsize; o.loadminifat()
    nfat = struct.unpack_from('<I', raw, 44)[0]; fats = [struct.unpack_from('<I', raw, 76 + 4 * i)[0] for i in range(nfat)]
    mf = []; s = o.first_mini_fat_sector
    while s < 0xfffffffa: mf.append(s); s = o.fat[s]
    A = adapters.RvtAdapter()
    for p in [('BasicFileInfo',), ('Global', 'PartitionTable')]:
        e = o.direntries[o._find('/'.join(p))]; s = e.isectStart; last = s
        while s < 0xfffffffa: last = s; s = o.minifat[s]
        b = bytearray(raw); struct.pack_into('<I', b, (mf[last // (ss // 4)] + 1) * ss + 4 * (last % (ss // 4)), 0xffffffff)
        assert [d for d in A.source_damage(bytes(b)) if 'ENDOFCHAIN' in d]

@pytest.mark.skipif(not os.path.exists(os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')), reason='no 71 sample')
def test_start_pointer_into_other_chain_flagged():
    import olefile
    P = os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')
    raw = open(P, 'rb').read(); o = olefile.OleFileIO(P); ss = o.sectorsize
    ds = []; s = o.first_dir_sector
    while s < 0xfffffffa: ds.append(s); s = o.fat[s]
    e1 = o._find(['Contents']); e2 = o._find(['Partitions', '59'])
    b = bytearray(raw); struct.pack_into('<I', b, (ds[e1 // (ss // 128)] + 1) * ss + (e1 % (ss // 128)) * 128 + 116, o.direntries[e2].isectStart)
    A = adapters.RvtAdapter()
    assert not [d for d in A.source_damage(raw) if 'ENDOFCHAIN' in d]
    assert [d for d in A.source_damage(bytes(b)) if 'ENDOFCHAIN' in d]
