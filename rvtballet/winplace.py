"""Remember where popped-out panel windows sit, relative to the main window (Hyprland backend via hyprctl).

Wayland clients cannot set their own position and Hyprland does not implement xdg-session-management, so a helper
thread watches `hyprctl clients -j`: panel windows are the clients of the main window's process whose title starts with
PREFIX; their offset and size relative to the main window is saved per panel title in <config>/rvt-ballet/panelwin.json,
and re-applied (setfloating + movewindowpixel + resizewindowpixel) when the panel window appears again.
Without Hyprland (no HYPRLAND_INSTANCE_SIGNATURE) start() does nothing. Other compositors can add a backend with the same
two functions (clients() -> list of dicts, apply(address, floating, x, y, w, h))."""
import json, os, subprocess, threading, time

PREFIX = 'rvt-ballet - '
MAIN_TITLE = 'RVT Ballet'
SETTLE = 2.0          # seconds after applying before geometry is recorded again


def _path():
    try:
        from .plat import dirs
        d = dirs.config_dir('rvt-ballet')
    except Exception:
        d = os.path.join(os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config'), 'rvt-ballet')
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, 'panelwin.json')


def load():
    try:
        return json.load(open(_path()))
    except Exception:
        return {}


def save(db):
    try:
        tmp = _path() + '.tmp'
        json.dump(db, open(tmp, 'w'), indent=1)
        os.replace(tmp, _path())
    except Exception:
        pass


def hypr_clients():
    return json.loads(subprocess.run(['hyprctl', 'clients', '-j'], capture_output=True, text=True, timeout=3).stdout or '[]')


def hypr_apply(address, floating, x, y, w, h):
    # this Hyprland is Lua-scriptable: stock `hyprctl dispatch` syntax does not work, go through `hyprctl eval` + hl.dsp
    lua = ('(function() for _, win in ipairs(hl.get_windows({})) do if tostring(win.address) == %s then '
           'hl.dispatch(hl.dsp.window.float({action = "enable", window = win})); '
           'hl.dispatch(hl.dsp.window.resize({x = %d, y = %d, exact = true, window = win})); '
           'hl.dispatch(hl.dsp.window.move({x = %d, y = %d, window = win})); return "ok" end end return "nf" end)()'
           % (json.dumps(address), w, h, x, y))
    subprocess.run(['hyprctl', 'eval', lua], capture_output=True, timeout=3)


def find_main(clients, pid=None):
    for c in clients:
        if c.get('title') == MAIN_TITLE and (pid is None or c.get('pid') == pid):
            return c


class Tracker:
    """Pure logic (testable): feed it client lists, it records and applies placements."""
    def __init__(self, db, dispatch, pid=None):
        self.db, self.dispatch, self.pid = db, dispatch, pid
        self.seen = {}      # address -> {'applied_at': t, 'last': (dx,dy,w,h,floating)}
        self.dirty = False

    def step(self, clients, now=None):
        now = time.time() if now is None else now
        live = {c['address'] for c in clients}
        for a in [a for a in self.seen if a not in live]: del self.seen[a]
        for c in clients:
            t = c.get('title') or ''
            if not t.startswith(PREFIX): continue
            main = find_main(clients, c.get('pid'))        # the main window of the same browser process (several rvt-ballet instances may run)
            if not main: continue
            mx, my = main['at']
            key, a = t[len(PREFIX):], c['address']
            geo = (c['at'][0] - mx, c['at'][1] - my, c['size'][0], c['size'][1], bool(c.get('floating')))
            st = self.seen.get(a)
            if st is None:
                st = self.seen[a] = {'applied_at': 0, 'last': geo}
                saved = self.db.get(key)
                if saved and saved.get('floating'):
                    self.dispatch(a, True, mx + saved['dx'], my + saved['dy'], saved['w'], saved['h'])
                    st['applied_at'] = now
                    continue
            if now - st['applied_at'] < SETTLE: continue
            if geo != st['last'] or key not in self.db:
                st['last'] = geo
                self.db[key] = {'dx': geo[0], 'dy': geo[1], 'w': geo[2], 'h': geo[3], 'floating': geo[4]}
                self.dirty = True


def start(pid=None, interval=1.5):
    if not os.environ.get('HYPRLAND_INSTANCE_SIGNATURE'): return None
    tr = Tracker(load(), hypr_apply, pid)

    def loop():
        while True:
            try:
                tr.step(hypr_clients())
                if tr.dirty: save(tr.db); tr.dirty = False
            except Exception:
                pass
            time.sleep(interval)
    t = threading.Thread(target=loop, daemon=True, name='winplace'); t.start()
    return t
