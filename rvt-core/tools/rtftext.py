#!/usr/bin/env python3
"""Text-run replacement inside the RTF byte array of a Revit TextNote
(TextNote.m_oSavedRtfData.obj.m_arrRtfStream = u32 length + RTF bytes, NUL terminated).
Pure helpers, no I/O: the editor owns reading/writing the record.
Rules (from the lab prototype judged in Revit 2024/2025/2026): the visible old text must occur exactly once;
only text is replaced, never control words; backslash, braces and non-ASCII are escaped (cp1252 as \\'xx,
anything else as \\uN?); the NUL stays; the u32 length is rewritten for the whole array."""
import struct


class RtfTextError(ValueError):
    pass


def encode_text(t):
    out = []
    for ch in t:
        c = ord(ch)
        if ch in '\\{}': out.append('\\' + ch)
        elif ch == '\n' or ch == '\r': raise RtfTextError('line breaks are paragraph structure (\\par); edit one line at a time')
        elif c < 128: out.append(ch)
        else:
            try: out.append("\\'%02x" % ch.encode('cp1252')[0])
            except UnicodeEncodeError: out.append('\\u%d?' % (c if c < 32768 else c - 65536))
    return ''.join(out).encode('ascii')


def replace_run(rtf, old, new):
    """rtf: RTF bytes (with the trailing NUL if present). Returns the new RTF bytes."""
    o = encode_text(old); n = encode_text(new)
    k = rtf.count(o)
    if k != 1: raise RtfTextError('old text occurs %d times in the RTF (need exactly 1): nothing changed' % k)
    return rtf.replace(o, n)


def pack_array(rtf):
    """the field as stored: u32 length + bytes"""
    return struct.pack('<I', len(rtf)) + rtf


def unpack_array(buf):
    (n,) = struct.unpack_from('<I', buf, 0)
    if n + 4 != len(buf): raise RtfTextError('array length prefix %d does not match %d bytes' % (n, len(buf) - 4))
    return bytes(buf[4:])
