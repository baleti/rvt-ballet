"""c6x-rvtwrite: SIMULTANEOUS remap of 8-byte little-endian element ids inside a record. A sequential replace cascades when the new ids overlap the old ones (1028040->1028042 then 1028042->1028044 remaps the first result again); found by the chained sheet-add check. One regex pass, left to right, no re-scan of replaced bytes."""
import re, struct
def remap_ids(buf, mapping):
    if not mapping: return bytearray(buf)
    pat = re.compile(b'|'.join(re.escape(struct.pack('<Q', k)) for k in mapping), re.S)
    return bytearray(pat.sub(lambda m: struct.pack('<Q', mapping[struct.unpack('<Q', m.group(0))[0]]), bytes(buf)))
