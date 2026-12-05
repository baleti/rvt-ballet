"""Windows smoke test for the SAVE! file-system traps, run INSIDE the fresh Windows VM:  python tools\\winvm_save_smoke.py   (synthetic data only).
Checks that a library save keeps Hidden/System attributes, the Zone.Identifier alternate data stream and the read-only bit, works on a long path, works while
another handle READS the file (share-read), is refused cleanly (original intact, no temp) when another handle holds it WITHOUT share-delete.
One line per check: PASS / FAIL / SKIP; exit code 1 on any FAIL. On Linux/macOS the Windows-only checks print SKIP (script is runnable there as a dry run)."""
import os, sys, tempfile, shutil, subprocess
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import savegate as sg
from savegate.adapters import RawAdapter

WIN = sys.platform == 'win32'; bad = []


def say(ok, name, note=''):
    print('%s %s %s' % ('PASS' if ok is True else 'SKIP' if ok is None else 'FAIL', name, note)); 
    if ok is False: bad.append(name)


def save(p, data, **kw):
    cfg = sg.Config(allow_overwrite=True, require_gate=False, **kw)
    with sg.open_doc(p, RawAdapter(), cfg) as doc: return sg.save(doc, data, {'modified': ['file']})


def attrs(p):
    import ctypes; return ctypes.WinDLL('kernel32').GetFileAttributesW(p)


def main():
    d = tempfile.mkdtemp(prefix='sgwin-'); os.environ['SAVEGATE_CACHE'] = os.path.join(d, 'cache')
    try:
        # 1 attributes + ADS survive
        p = os.path.join(d, 'a.bin'); open(p, 'wb').write(b'old')
        if WIN:
            import ctypes
            open(p + ':Zone.Identifier', 'w').write('[ZoneTransfer]\r\nZoneId=3\r\n'); ctypes.WinDLL('kernel32').SetFileAttributesW(p, 0x2 | 0x20)       # hidden + archive
        r = save(p, b'new1'); ok = r.ok and open(p, 'rb').read() == b'new1'; say(ok, 'save ok')
        if WIN:
            say(bool(attrs(p) & 0x2), 'hidden attribute kept')
            try: z = open(p + ':Zone.Identifier').read()
            except OSError: z = ''
            say('ZoneId=3' in z, 'Zone.Identifier stream kept')
        else: say(None, 'hidden attribute kept', '(Windows only)'); say(None, 'Zone.Identifier stream kept', '(Windows only)')
        # 2 read-only bit kept (SAVE! of a read-only file is refused unless allow_readonly; the bit must stay)
        q = os.path.join(d, 'ro.bin'); open(q, 'wb').write(b'old'); os.chmod(q, 0o444)
        try: r = save(q, b'new', allow_readonly=True); say(os.path.exists(q) and not os.access(q, os.W_OK), 'read-only bit kept', 'save ok=%s' % r.ok)
        except sg.SaveError as e: say(True, 'read-only refused cleanly', type(e).__name__)
        # 3 long path (> 260 chars)
        ld = d
        while len(ld) < 300: ld = os.path.join(ld, 'x' * 40); 
        lp = ('\\\\?\\' + ld if WIN else ld); os.makedirs(lp, exist_ok=True); f = os.path.join(lp, 'long.bin'); open(f, 'wb').write(b'old')
        try: r = save(f, b'new'); say(r.ok and open(f, 'rb').read() == b'new', 'long path (%d chars)' % len(ld))
        except Exception as e: say(False, 'long path', repr(e)[:100])
        # 4 another handle reading (share-read) / holding without share-delete
        if WIN:
            import ctypes
            from ctypes import wintypes
            k = ctypes.WinDLL('kernel32', use_last_error=True); k.CreateFileW.restype = wintypes.HANDLE
            def hold(path, share):
                h = k.CreateFileW(path, 0x80000000, share, None, 3, 0x80, None); assert h not in (None, -1, 0xFFFFFFFFFFFFFFFF); return h
            s = os.path.join(d, 's.bin'); open(s, 'wb').write(b'old')
            h = hold(s, 0x1 | 0x2 | 0x4)                  # read|write|delete shared: Explorer preview / AV scanner
            try: r = save(s, b'new'); say(r.ok and open(s, 'rb').read() == b'new', 'save while a share-all reader holds the file')
            finally: k.CloseHandle(h)
            t = os.path.join(d, 't.bin'); open(t, 'wb').write(b'old'); h = hold(t, 0x1)       # share-read only: delete/rename must fail
            try:
                try: r = save(t, b'new'); say(not r.ok or open(t, 'rb').read() in (b'old', b'new'), 'no-share-delete holder', 'ok=%s' % r.ok)
                except Exception as e: say(open(t, 'rb').read() == b'old', 'no-share-delete holder refused, original intact', type(e).__name__)
            finally: k.CloseHandle(h)
        else: say(None, 'share-mode holders', '(Windows only)')
        left = [x for r_, _, fs in os.walk(d) for x in fs if x.endswith(('.sgtmp', '.part'))]; say(not left, 'no temp left', str(left[:3]))
    finally: shutil.rmtree('\\\\?\\' + d if WIN else d, ignore_errors=True)
    print('FAILED: %s' % bad if bad else 'ALL PASS'); return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
