"""Location of the gate file: $SAVEGATE_GATE, else the OS-native config dir.

Linux: ~/.config/savegate/gate.json (unchanged).
Windows: %APPDATA%/savegate/gate.json.  macOS: ~/Library/Application Support/savegate/gate.json.
If the native file does not exist but the legacy ~/.config one does, the legacy one is used
(an existing opt-in keeps working)."""
import os, sys


def _native(platform=None, env=None):
    platform = platform or sys.platform; env = os.environ if env is None else env
    home = os.path.expanduser('~')
    if platform == 'win32':
        base = env.get('APPDATA') or os.path.join(home, 'AppData', 'Roaming')
    elif platform == 'darwin':
        base = os.path.join(home, 'Library', 'Application Support')
    else:
        base = os.path.join(home, '.config')
    return os.path.join(base, 'savegate', 'gate.json')


def gate_path(platform=None, env=None):
    env = os.environ if env is None else env
    if env.get('SAVEGATE_GATE'): return env['SAVEGATE_GATE']
    n = _native(platform, env)
    legacy = os.path.join(os.path.expanduser('~'), '.config', 'savegate', 'gate.json')
    if not os.path.exists(n) and os.path.exists(legacy): return legacy
    return n
