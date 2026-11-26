"""c2x-rvtwrite 200: the rvt save config caps the backup history by bytes (default 12 GB, RVTBALLET_BACKUP_MAX_GB, 0 = unlimited): 20 full copies of a 1 GB model must not fill the user's disk; the oldest backup (state before the first overwrite) and the newest are kept by savegate's prune. Synthetic bytes only."""
import os, sys, tempfile
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, HERE)
_T = tempfile.mkdtemp(); os.environ['SAVEGATE_CACHE'] = _T + '/c'; os.environ['SAVEGATE_JOURNAL'] = _T + '/j'
from rvtballet import save
ss = save.SaveSessions()
if not ss.available: print('skip'); sys.exit(0)
assert ss.cfg.backup_max_bytes == 12 * 2 ** 30, ss.cfg.backup_max_bytes
os.environ['RVTBALLET_BACKUP_MAX_GB'] = '0'; assert save.SaveSessions().cfg.backup_max_bytes == 0
os.environ['RVTBALLET_BACKUP_MAX_GB'] = 'junk'; assert save.SaveSessions().cfg.backup_max_bytes == 12 * 2 ** 30
os.environ['RVTBALLET_BACKUP_MAX_GB'] = '0.00001'      # ~10 KB: the history is pruned by size
cfg = save.SaveSessions().cfg; assert 0 < cfg.backup_max_bytes < 20000
sg = save._import(); from savegate import backup as B
p = _T + '/m.rvt'
for i in range(8): open(p, 'wb').write((b'%d' % i) * 4000); B.make_backup(p, cfg.backup_keep, cfg.backup_max_bytes)
bl = B.list_backups(p); tot = sum(b[2] for b in bl)
assert len(bl) < 8 and open(bl[-1][1], 'rb').read() == b'0' * 4000 and open(bl[0][1], 'rb').read() == b'7' * 4000, [b[0] for b in bl]
print('OK', len(bl), 'backups kept of 8, total', tot)
