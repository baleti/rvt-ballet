"""Recently opened Revit files (.rvt .rfa .rte): ~/.config/rvt-ballet/recent.json, newest first, recorded by cli.open_path (every way of opening goes through it)."""
import os, json, time

EXT = ('.rvt', '.rfa', '.rte')
MAX = 30


def _file():
    from . import plat
    return os.path.join(plat.dirs.config_dir('rvt-ballet'), 'recent.json')


def load():
    try: return [e for e in json.load(open(_file())) if isinstance(e, dict) and e.get('path')]
    except (OSError, ValueError): return []


def add(path):
    path = os.path.realpath(os.path.expanduser(path))
    if not path.lower().endswith(EXT): return
    items = [e for e in load() if e['path'] != path]
    items.insert(0, {'path': path, 'name': os.path.basename(path), 'opened': int(time.time())})
    try:
        os.makedirs(os.path.dirname(_file()), exist_ok=True)
        tmp = _file() + '.tmp'; json.dump(items[:MAX], open(tmp, 'w'), indent=1); os.replace(tmp, _file())
    except OSError: pass


def listing():
    return [dict(e, exists=os.path.isfile(e['path'])) for e in load()]
