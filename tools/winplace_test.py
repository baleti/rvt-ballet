"""Unit test of rvtballet.winplace.Tracker with synthetic hyprctl client lists."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from rvtballet import winplace as W

def cl(addr, title, at, size, floating=True, pid=10): return {'address': addr, 'title': title, 'at': list(at), 'size': list(size), 'floating': floating, 'pid': pid}
calls = []
db = {}
tr = W.Tracker(db, lambda *a: calls.append(a))
main = cl('0xm', 'RVT Ballet', (1000, 50), (1900, 1000), False)
# first sight, nothing saved: nothing applied, geometry recorded
tr.step([main, cl('0x1', 'rvt-ballet - Select by category', (1100, 200), (500, 400))], now=100)
assert not calls and db['Select by category'] == {'dx': 100, 'dy': 150, 'w': 500, 'h': 400, 'floating': True}, db
# user moves it: recorded
tr.step([main, cl('0x1', 'rvt-ballet - Select by category', (1300, 300), (600, 450))], now=105)
assert db['Select by category']['dx'] == 300 and db['Select by category']['w'] == 600
# main window moves: offset unchanged, nothing recorded as a change
tr.step([cl('0xm', 'RVT Ballet', (0, 0), (1900, 1000), False), cl('0x1', 'rvt-ballet - Select by category', (300, 250), (600, 450))], now=110)
assert db['Select by category']['dx'] == 300 and db['Select by category']['dy'] == 250, db
# restart: window reappears at the compositor's default spot, saved placement is applied relative to the new main position
tr2 = W.Tracker(db, lambda *a: calls.append(a))
tr2.step([cl('0xm', 'RVT Ballet', (200, 100), (1900, 1000), False), cl('0x7', 'rvt-ballet - Select by category', (0, 0), (300, 300), True)], now=200)
assert calls == [('0x7', True, 500, 350, 600, 450)], calls
# tiled (non-floating) panels are not forced
calls.clear(); db['T'] = {'dx': 1, 'dy': 1, 'w': 9, 'h': 9, 'floating': False}
tr2.step([cl('0xm', 'RVT Ballet', (200, 100), (1900, 1000), False), cl('0x8', 'rvt-ballet - T', (0, 0), (300, 300), False)], now=300)
assert not calls
# other process' windows are ignored
calls.clear(); tr2.step([cl('0xm', 'RVT Ballet', (0, 0), (1, 1), False), cl('0x9', 'rvt-ballet - X', (5, 5), (9, 9), True, pid=99)], now=400)
assert 'X' not in db
print('winplace unit tests PASS')
