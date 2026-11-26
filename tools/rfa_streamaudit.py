#!/usr/bin/env python3
"""rfa_streamaudit.py DIR [DIR...] : VM-free structural audit of every .rfa below the directories (public-sample or local runs; prints aggregate counts and short ids only).
Checks per file: OLE opens; PartAtom parses as XML; TransmissionData = 4-byte length + UTF-16 XML that parses and whose length matches; the first gzip member of Contents and Partitions/* decompresses completely (CRC valid); BasicFileInfo non-empty. Exit 1 on any finding."""
import re, sys, os, glob, zlib, struct
import xml.etree.ElementTree as ET
import olefile


def members(data):
    n = 0
    while data:
        if data[:2] != b'\x1f\x8b': return n, 'trailing non-gzip bytes (%d)' % len(data)
        d = zlib.decompressobj(31)
        try: d.decompress(data)
        except zlib.error as e: return n, 'gzip error %s' % e
        if not d.eof: return n, 'truncated gzip member'
        data = d.unused_data; n += 1
    return n, None


def _fullparse(d):
    try:
        import sys as _s, os as _o
        _r = _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))
        for q in (_r, _o.path.join(_r, 'rvtx')):
            if q not in _s.path: _s.path.insert(0, q)
        from rvtx import partition as PT
        import rvt2text as T
    except Exception: return None      # decoder not importable: first-member check only
    try: j = T.joined(d)
    except Exception as e: return 'stream does not decode: %s' % str(e)[:60]
    last = None
    for W in (4, 8):
        try: PT.parse_joined(j, W); last = None; break
        except Exception as e: last = e
    if last: return 'documents do not parse to the end: %s' % str(last)[:60]
    # joined() inflates raw deflate and never checks the gzip CRC/length trailer: check every member here
    try:
        data = T.strip_pages(d); spans = T._member_spans(data) or []
    except Exception: spans = []
    for a, b in spans:
        z = zlib.decompressobj(31)
        try: z.decompress(bytes(data[a:]))
        except zlib.error as e: return 'gzip member at %d: %s' % (a, str(e)[:40])
        if not z.eof: return 'gzip member at %d truncated' % a
    return None


def _stripped_gzip_ok(d):
    """True if the stream is one complete valid gzip member once the ECC page structure is removed; None if the decoder is unavailable"""
    try:
        import sys as _s
        _r = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for q in (_r, os.path.expanduser('~/rvt-research')):
            if q not in _s.path: _s.path.insert(0, q)
        import rvt2text as T
        sd = bytes(T.strip_pages(d)); i = sd.find(b'\x1f\x8b\x08'); z = zlib.decompressobj(31)
        if i < 0: return False
        z.decompress(sd[i:]); return bool(z.eof)
    except zlib.error: return False
    except Exception: return None


def _idcheck(o):
    """The element ids of Global/ElemTable must all occur among the ids of the partition records (a foreign or mismatched Partitions stream is internally valid but fails here)."""
    try:
        sys_ = __import__('sys'); r = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for q in (r, os.path.expanduser('~/rvt-research')):
            if q not in sys_.path: sys_.path.insert(0, q)
        from rvtx import partition as PT
        import rvt2text as T
    except Exception: return None
    try:
        d = o.openstream('Global/ElemTable').read(); i = d.find(b'\x1f\x8b\x08')
        et = zlib.decompressobj(31).decompress(d[i:])
        n = struct.unpack('<I', et[2:6])[0]
        W = 8 if et[:2] == b'\x83\x05' else 4      # 2024+: 40-byte rows with 8-byte ids; 2017-2023: 28-byte rows with 4-byte ids
        R = 40 if W == 8 else 28
        if len(et) < 6 + R * n: return None
        ids = {int.from_bytes(et[6 + R * k:6 + R * k + W], 'little') for k in range(n)}
        h = set()
        for nm in ['/'.join(x) for x in o.listdir()]:
            if nm.startswith('Partitions/'):
                for doc in PT.parse_joined(T.joined(o.openstream(nm).read()), W): h |= {x[0] & ((1 << 8 * W) - 1) for x in doc['H']}
        h.discard((1 << 8 * W) - 1)
    except Exception: return None
    if ids - h: return 'ElemTable lists %d element ids that no partition record has (foreign or mismatched Partitions stream)' % len(ids - h)   # partitions may hold extra ids (190 in some public samples), so one direction only
    return None


def audit(f):
    bad = []
    try: o = olefile.OleFileIO(f)
    except Exception as e: return ['ole: %s' % e]
    try:
        names = {'/'.join(x) for x in o.listdir()}
        used = [i for i, v in enumerate(o.fat) if v != 0xFFFFFFFF]      # whole sectors after the last allocated one (600/600 local rfa have none)
        if used and o.nb_sect - 1 - max(used) > 0: bad.append('%d unallocated sector(s) after the last used one' % (o.nb_sect - 1 - max(used)))
        try: ET.fromstring(o.openstream('PartAtom').read())
        except Exception as e: bad.append('PartAtom xml: %s' % e)
        t = o.openstream('TransmissionData').read() if 'TransmissionData' in names else b''
        try:
            n = struct.unpack('<I', t[:4])[0]
            if n * 2 != len(t) - 4: bad.append('TransmissionData length %d chars vs %d bytes' % (n, len(t) - 4))
            ET.fromstring(t[4:].decode('utf-16le').lstrip('﻿'))
        except Exception as e: bad.append('TransmissionData: %s' % e)
        bfi = o.openstream('BasicFileInfo').read()
        _bt = bfi.decode('utf-16le', 'replace') if bfi[:2] != b'\0\0' and b'F\0o\0r\0m\0a\0t\0' in bfi[:400] else bfi[1:].decode('utf-16le', 'replace')
        _fm = re.search(r'Format:\s*(\d{4})', _bt)
        if bfi and not (_fm and 2010 <= int(_fm.group(1)) <= 2035 and 'Last Save Path:' in _bt): bad.append('BasicFileInfo lacks a plausible Format/Last Save Path field')
        if not bfi: bad.append('BasicFileInfo empty')
        elif re.search(r'(?:[/\\]home[/\\]|[A-Za-z]:[/\\]|\w[/\\]\w)', bfi.decode('utf-16le', 'replace')): bad.append('BasicFileInfo carries a host path (absolute or relative) (pre-fix output: re-lift)')
        _req = {'BasicFileInfo', 'Contents', 'Formats/Latest', 'Global/ContentDocuments', 'Global/DocumentIncrementTable', 'Global/ElemTable', 'Global/History', 'Global/Latest', 'Global/PartitionTable', 'PartAtom', 'RevitPreview4.0', 'TransmissionData'}   # present and non-empty in 1195/1195 local rfa
        for _n in sorted(_req - names): bad.append('stream %s missing' % _n)
        if not any(x.startswith('Partitions/') for x in names): bad.append('no Partitions/* stream')
        for _n in sorted(names):
            if o.get_size(_n) == 0: bad.append('stream %s is empty' % _n)
        _m = _idcheck(o)
        if _m: bad.append(_m)
        for s in sorted(names):
            if s in ('Global/ElemTable', 'Global/Latest', 'Global/DocumentIncrementTable', 'Global/PartitionTable', 'Global/History', 'Global/ContentDocuments'):      # 8-byte header + one gzip member (1192/1192 public-sample files decode)
                d = o.openstream(s).read(); i = d.find(b'\x1f\x8b\x08'); z = zlib.decompressobj(31)
                try: z.decompress(d[i:] if i >= 0 else b'')
                except zlib.error as e:
                    # a stream that spans several ECC pages (nested-family ContentDocuments, 90 KB) carries page headers inside the gzip data: strip them and retry
                    z2 = _stripped_gzip_ok(d)
                    if z2 is not True: bad.append('%s: gzip error %s' % (s, e))
                    continue
                if i < 0 or not z.eof:
                    if _stripped_gzip_ok(d) is not True: bad.append('%s: no complete gzip member' % s)
            if s == 'Contents' or s.startswith('Partitions/'):
                d = o.openstream(s).read(); i = d.find(b'\x1f\x8b\x08')      # a short header precedes the gzip data
                if i < 0: bad.append('%s: no gzip member' % s); continue
                z = zlib.decompressobj(31)
                try: z.decompress(d[i:])
                except zlib.error as e: bad.append('%s: gzip error %s' % (s, e)); continue
                if not z.eof: bad.append('%s: truncated gzip member' % s)
                if s.startswith('Partitions/'):      # every ECC page has valid parity (199/199 clean public-sample streams pass)
                    try:
                        import sys as _s, os as _o
                        _w = _o.path.expanduser(_o.environ.get('RVT_RESEARCH', '~/rvt-research') + '/write-lab')
                        if _w not in _s.path: _s.path.insert(0, _w)
                        import ecc
                        for k in range(0, len(d), 65249):
                            if not ecc.check(d[k:k + 65249]): bad.append('%s: ECC page %d has bad parity' % (s, k // 65249))
                    except ImportError: pass
                    except Exception as e: bad.append('%s: ECC check error %s' % (s, str(e)[:40]))
                if s.startswith('Partitions/'):      # whole stream: every ECC page + gzip member decodes and the documents parse to the end (W=4 up to 2023, 8 from 2024)
                    err = _fullparse(d)
                    if err: bad.append('%s: %s' % (s, err))
    finally: o.close()
    return bad


def sibling_odd(files):
    """{file: stream name} for Formats/Latest / RevitPreview4.0 that differ from the majority of same-length siblings (a flipped byte in a stream that has no CRC)."""
    import hashlib, collections
    odd = {}
    for sname in ('Formats/Latest', 'RevitPreview4.0'):      # RevitPreview4.0: identical 554 bytes in all 1192 public-sample rfa
        grp = collections.defaultdict(lambda: collections.defaultdict(list))
        for f in files:
            try:
                o = olefile.OleFileIO(f)
                try: d = o.openstream(sname).read()
                finally: o.close()
            except Exception: continue
            grp[len(d)][hashlib.sha1(d).hexdigest()].append(f)
        for L, hs in grp.items():
            if len(hs) > 1:
                top = max(hs, key=lambda h: len(hs[h]))
                for h, fl in hs.items():
                    if h != top and len(fl) < len(hs[top]):
                        for f in fl: odd[f] = sname
    return odd


if __name__ == '__main__':
    files = [f for d in sys.argv[1:] for f in glob.glob(os.path.join(d, '**', '*.rfa'), recursive=True)]
    nbad = 0
    # Formats/Latest is a schema table, not CRC-checkable (Revit's own files fail gzip CRC too). Files of one length must hold identical bytes: a minority hash is a flipped byte.
    odd = sibling_odd(files)
    for f in sorted(odd): nbad += 1; print('FINDING', os.path.basename(f)[:40], '%s differs from the other files of the same length (flipped byte?)' % odd[f])
    for f in sorted(files):
        b = audit(f)
        if b: nbad += 1; print('FINDING', os.path.basename(f)[:40], '; '.join(b)[:200])
    print('rfa %d, with findings %d' % (len(files), nbad)); sys.exit(1 if nbad else 0)
