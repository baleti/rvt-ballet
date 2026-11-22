"""savegate.backup.make_backup must never 'reuse' a newest backup whose name matches the source hash but whose bytes do not (a truncated/poisoned earlier backup).
It must write a fresh verified backup equal to the source. Synthetic bytes only."""
import os, sys, tempfile, shutil, hashlib
sys.path.insert(0, os.path.expanduser('~/src/savegate'))
from savegate import backup
T = tempfile.mkdtemp(); os.environ['SAVEGATE_BACKUP'] = T + '/bk'
try:
    p = T + '/m.rvt'; data = os.urandom(300000); open(p, 'wb').write(data); h = hashlib.sha256(data).hexdigest()
    b1 = backup.make_backup(p); assert open(b1, 'rb').read() == data
    open(b1, 'wb').write(data[:1000])                      # poison: same name (hash suffix), truncated content
    b2 = backup.make_backup(p)
    assert open(b2, 'rb').read() == data, 'poisoned backup was reused'
    assert b2 != b1, 'same path returned for a poisoned backup'
    print('poisoned backup not reused OK')
finally: shutil.rmtree(T, True)
