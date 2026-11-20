"""Hostile CFB structure in the SOURCE (synthetic mutation of a small Autodesk-style scene): a FAT entry made into a self-loop, a FAT entry pointing outside the file, a directory entry size larger than its chain.
A no-edit SAVE AS / in-place save must either refuse (exception, source untouched) or write bytes identical to the mutated source; never a silently altered output. Skips without the scene."""
import os, sys, struct, tempfile, shutil, hashlib
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, HERE)
SC = os.environ.get('HOSTILE_SRC') or os.path.expanduser('~/rvt-research/write-lab/scenes/classtests/2024_writer_cols2.rte')
if not os.path.exists(SC): print('skipped (scene missing)'); sys.exit(0)
T = tempfile.mkdtemp(); os.environ.update(SAVEGATE_JOURNAL=T + '/j', SAVEGATE_CACHE=T + '/c', RVTBALLET_EDIT_BACKEND='rvtedit')
from rvtballet import save
save._import(); import savegate as sg
import olefile
o = olefile.OleFileIO(SC); ss = o.sectorsize
big = max((e for e in o.direntries if e and e.entry_type == 2), key=lambda e: e.size)
chain = []; s = big.isectStart
while s not in (olefile.ENDOFCHAIN, olefile.FREESECT) and len(chain) < 10**6: chain.append(s); s = o.fat[s]
fatsecs = [x for x in struct.unpack('<109I', open(SC, 'rb').read(512)[76:76 + 436]) if x < 0xFFFFFFFA]
def fatpos(sec): return (fatsecs[sec // (ss // 4)] + 1) * ss + (sec % (ss // 4)) * 4
raw = open(SC, 'rb').read(); cases = {}
b = bytearray(raw); k = chain[len(chain) // 2]; b[fatpos(k):fatpos(k) + 4] = struct.pack('<I', k); cases['selfloop'] = bytes(b)
b = bytearray(raw); b[fatpos(k):fatpos(k) + 4] = struct.pack('<I', 0x7FFFFF00); cases['outside'] = bytes(b)
b = bytearray(raw); b[fatpos(chain[-1]):fatpos(chain[-1]) + 4] = struct.pack('<I', chain[0]); cases['cycle_to_head'] = bytes(b)

hdr = raw[:512]; dirs = []; sec = struct.unpack('<I', hdr[48:52])[0]
while sec < 0xFFFFFFFA and len(dirs) < 10**5: dirs.append(sec); sec = o.fat[sec]
def entpos(sid): return (dirs[sid // (ss // 128)] + 1) * ss + (sid % (ss // 128)) * 128
sid = o.direntries.index(big)
b = bytearray(raw); b[entpos(sid) + 120:entpos(sid) + 124] = struct.pack('<I', big.size + 50 * 1048576); cases['dirsize_oversize'] = bytes(b)
b = bytearray(raw); b[entpos(sid) + 120:entpos(sid) + 124] = struct.pack('<I', 0); cases['dirsize_zero'] = bytes(b)
mini = [e for e in o.direntries if e and e.entry_type == 2 and e.size < o.minisectorcutoff and e.size > 64]
mf = struct.unpack('<I', hdr[60:64])[0]
if mini and mf < 0xFFFFFFFA:
    m0 = mini[0].isectStart; b = bytearray(raw); q = (mf + 1) * ss + m0 * 4; b[q:q + 4] = struct.pack('<I', m0); cases['minifat_selfloop'] = bytes(b)
other = next(e for e in o.direntries if e and e.entry_type == 2 and e is not big)
oid = o.direntries.index(other); bp, op = entpos(sid), entpos(oid)
b = bytearray(raw); b[op:op + 66] = raw[bp:bp + 66]; cases['dup_stream_name'] = bytes(b)
b = bytearray(raw); b[30:32] = struct.pack('<H', 12 if ss == 512 else 9); cases['sector_shift_flip'] = bytes(b)
b = bytearray(raw); b[entpos(sid) + 116:entpos(sid) + 120] = struct.pack('<I', 0xFFFFFFF0); cases['stream_start_bogus'] = bytes(b)
import zlib, re
def _members(stream):
    out = []; pos = 0
    for m in re.finditer(b'\x1f\x8b\x08', stream):
        a = m.start()
        if a < pos: continue
        dz = zlib.decompressobj(-15)
        try: x = dz.decompress(stream[a + 10:])
        except Exception: continue
        used = len(stream) - a - 10 - len(dz.unused_data); foot = dz.unused_data[:8]
        if len(foot) < 8: continue
        crc, isz = struct.unpack('<II', foot)
        if crc != zlib.crc32(x) & 0xffffffff or isz != len(x): continue
        out.append((a, struct.pack('<II', crc, isz), len(x))); pos = a + used + 18
    return out
ms = []
parts_ = [p_ for p_ in o.listdir() if p_[0] == 'Partitions']
if parts_: ms = _members(o.openstream(max(parts_, key=lambda p_: o.get_size(p_))).read())
if ms:
    for tag, (a, foot, n) in (('gzip_crc_flip', ms[len(ms) // 2]), ('gzip_isize_flip', ms[len(ms) // 3])):
        pos = [i for i in range(len(raw) - 8) if raw[i:i + 8] == foot]
        if len(pos) == 1:
            b = bytearray(raw); k = pos[0] + (0 if tag == 'gzip_crc_flip' else 4); b[k] ^= 0x01; cases[tag] = bytes(b)
bad = []
for name, data in cases.items():
    d = tempfile.mkdtemp(dir=T); p = d + '/src.rte'; open(p, 'wb').write(data); h0 = hashlib.sha256(data).hexdigest()
    try:
        s_ = save.SaveSessions(sg.Config(allow_overwrite=True, require_gate=False, verify=False)); dd = s_.doc('m', p)
        dmg = save.source_damage(bytes(dd.buf))
        try: save.save_overwrite(s_, 'm', p, new_bytes=bytes(dd.buf), manifest={'modified': []}); res = 'SAVED damage=%s' % bool(dmg)
        except Exception as e: res = 'REFUSED(save) ' + type(e).__name__
        dest = d + '/copy.rte'
        try: save.save_as(s_, 'm', p, dest, new_bytes=bytes(dd.buf), manifest={'modified': []}); sa = 'SAVEAS_OK'
        except Exception as e: sa = 'SAVEAS_REFUSED'
        if sa == 'SAVEAS_OK' and dmg: bad.append((name, 'save_as wrote a copy of a damaged source'))
        if sa == 'SAVEAS_REFUSED' and (os.path.exists(dest) or [f for f in os.listdir(d) if f not in ('src.rte', 'copy.rte')]): bad.append((name, 'leftover after refused save_as', os.listdir(d)))
        res += ' ' + sa
        if res.startswith('SAVED') and not dmg: bad.append((name, 'hostile FAT accepted by source_damage and saved'))
    except Exception as e: res = 'REFUSED(load) ' + type(e).__name__
    if hashlib.sha256(open(p, 'rb').read()).hexdigest() != h0: bad.append((name, 'source modified'))
    print(name, res)
shutil.rmtree(T, ignore_errors=True)
assert not bad, bad
print('OK', len(cases), 'cases')
