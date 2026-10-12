"""aiohttp sub-application serving sheets and 2D views as SVG.
Mount in another aiohttp app:   app.add_subapp('/sheets/', make_app(resolver))   where resolver(mid) -> path of the .rvt for model id `mid`
Standalone:                     ./rvt-sheets serve FILE.rvt [--port 8810]   (model id 'local'; prints the URL, opens nothing)
Routes (relative to the mount point):
  GET  /                         page (web/index.html): sheet + view browser, SVG viewer with pan/zoom, progress card while loading
  GET  /api/{mid}/status         {'state': loading|ready|error, 'stage', 'percent', 'error'}; starts loading on first call
  GET  /api/{mid}/doc.json       sheets (number, name, viewports) and drawable views (id, name, kind, scale); 202 while loading
  GET  /api/{mid}/sheet/{id}.svg full sheet (title block, viewports, titles)
  GET  /api/{mid}/view/{id}.svg  one view at its scale
SVGs are cached in ~/.cache/rvt-sheets/<key>/ keyed by file path/size/mtime and the rvtsheets code stamp."""
import os, sys, json, hashlib, asyncio, glob, functools, threading, time, traceback
from concurrent.futures import ThreadPoolExecutor
from aiohttp import web

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(os.path.dirname(HERE), 'web')
CACHE = os.environ.get('RVT_SHEETS_CACHE', os.path.expanduser('~/.cache/rvt-sheets'))
DRAWABLE = ('plan', 'section', 'drafting', 'legend', '3d')
_pool = ThreadPoolExecutor(1)                 # one drawing job at a time (memory)


def code_stamp():
    h = hashlib.md5()
    for f in sorted(glob.glob(os.path.join(HERE, '*.py'))): h.update(open(f, 'rb').read())
    return h.hexdigest()[:8]


class Model:
    def __init__(self, path):
        self.path = path; self._dec = None; self._doc = None; self._drawer = None
        st = os.stat(path); self.size = st.st_size
        self.key = hashlib.md5(('%s|%d|%d|%s' % (path, st.st_size, int(st.st_mtime), code_stamp())).encode()).hexdigest()[:16]
        self.dir = os.path.join(CACHE, self.key); os.makedirs(self.dir, exist_ok=True)
        self.state = 'idle'; self.stage = ''; self.t0 = None; self.error = None; self.lock = threading.Lock(); self._summary = None
        self.expected = self._expected_seconds()

    def _expected_seconds(self):
        """reader decode time estimate (first open; later opens hit the reader cache): ~1.5 s per MB, measured on the corpus"""
        try: return float(open(os.path.join(self.dir, 'load_seconds')).read())
        except Exception: return max(5.0, self.size / 1e6 * 1.5)

    def start(self):
        with self.lock:
            if self.state != 'idle': return
            self.state = 'loading'; self.t0 = time.time()
        threading.Thread(target=self._load, daemon=True).start()

    def _load(self):
        try:
            self.stage = 'reading the .rvt (records, graphics index)'
            from .decode import Decoder
            from .viewdraw import ViewDrawer
            self._dec = Decoder(self.path)
            self.stage = 'decoding views, sheets, styles'
            self._doc = self._dec.doc()
            self._drawer = ViewDrawer(self._dec, self._doc)
            self._summary = self._make_summary()
            open(os.path.join(self.dir, 'load_seconds'), 'w').write('%.1f' % (time.time() - self.t0))
            self.t_ready = time.time(); self.state = 'ready'; self.stage = 'ready'
        except Exception as ex:
            self.error = '%s: %s' % (type(ex).__name__, ex); self.trace = traceback.format_exc(); self.state = 'error'
            print('rvt-sheets: load failed for %s\n%s' % (self.path, self.trace), file=sys.stderr)

    def status(self):
        self.start()
        pct = 100 if self.state == 'ready' else min(95, int(100 * (time.time() - (self.t0 or time.time())) / max(self.expected, 1)))
        return {'state': self.state, 'stage': self.stage, 'percent': pct, 'error': self.error, 'file': os.path.basename(self.path),
                'elapsed': round((getattr(self, 't_ready', None) or time.time()) - (self.t0 or time.time()), 1)}

    def _make_summary(self):
        doc = self._doc
        sheets = [{'id': s['id'], 'number': s.get('sheetNumber'), 'name': s.get('name'),
                   'views': [vp['view'] for vp in s['viewports'] if vp['view'] in doc['views']]} for s in doc['sheets'].values()]
        views = [{'id': v['id'], 'name': v['name'], 'kind': v['kind'], 'scale': v.get('scale')} for v in doc['views'].values()
                 if not v.get('template') and v.get('kind') in DRAWABLE and v.get('name') and not v.get('error')]
        return {'file': os.path.basename(self.path), 'sheets': sorted(sheets, key=lambda s: str(s['number'])),
                'views': sorted(views, key=lambda v: (v['kind'], v['name']))}

    def summary(self):
        return self._summary

    def svg(self, kind, eid):
        fn = os.path.join(self.dir, '%s_%d.svg' % (kind, eid))
        if os.path.exists(fn): return open(fn).read()
        dec, doc = self._dec, self._doc
        if kind == 'sheet':
            from .compose import sheet_svg
            s = sheet_svg(dec, eid, doc, self._drawer, log=lambda *a: None)
        else:
            from .viewsvg import view_svg
            v = doc['views'][eid]
            s = view_svg(self._drawer.draw(eid), v.get('scale') or 100)
        open(fn + '.tmp', 'w').write(s); os.replace(fn + '.tmp', fn)
        return s


def error_svg(msg):
    import html
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="200mm" height="40mm" viewBox="0 0 200 40"><rect width="100%" height="100%" fill="#fff"/>'
            '<text x="5" y="20" font-family="sans-serif" font-size="5" fill="#b00">could not draw: %s</text></svg>' % html.escape(msg[:150]))


def make_app(resolver):
    models = {}

    def model(mid):
        if mid not in models:
            p = resolver(mid)
            if not p or not os.path.exists(p): raise web.HTTPNotFound(text='unknown model %s' % mid)
            models[mid] = Model(p)
        return models[mid]

    async def run(fn, *a):
        return await asyncio.get_running_loop().run_in_executor(_pool, functools.partial(fn, *a))

    async def index(req): return web.FileResponse(os.path.join(WEB, 'index.html'))

    async def status(req): return web.json_response(model(req.match_info['mid']).status())

    async def doc(req):
        m = model(req.match_info['mid']); st = m.status()
        if st['state'] != 'ready': return web.json_response(st, status=202 if st['state'] == 'loading' else 500)
        return web.json_response(m.summary())

    async def drawing(req, kind):
        m = model(req.match_info['mid'])
        if m.status()['state'] != 'ready': return web.Response(text=error_svg('model not loaded yet'), content_type='image/svg+xml', status=202)
        try: s = await run(m.svg, kind, int(req.match_info['id']))
        except Exception as ex:
            traceback.print_exc(); s = error_svg('%s %s: %s: %s' % (kind, req.match_info['id'], type(ex).__name__, ex))
        return web.Response(text=s, content_type='image/svg+xml')

    app = web.Application()
    app.router.add_get('/', index)
    app.router.add_get('/api/{mid}/status', status)
    app.router.add_get('/api/{mid}/doc.json', doc)
    app.router.add_get('/api/{mid}/sheet/{id}.svg', lambda r: drawing(r, 'sheet'))
    app.router.add_get('/api/{mid}/view/{id}.svg', lambda r: drawing(r, 'view'))
    app.router.add_static('/static/', WEB, follow_symlinks=False)
    app['preload'] = lambda mid: model(mid).start()
    return app


def main():
    import argparse
    ap = argparse.ArgumentParser(prog='rvt-sheets serve'); ap.add_argument('file'); ap.add_argument('--port', type=int, default=8810)
    ap.add_argument('--host', default='127.0.0.1'); a = ap.parse_args()
    path = os.path.abspath(a.file)
    if not os.path.exists(path): sys.exit('no such file: %s' % path)
    root = web.Application(); app = make_app(lambda mid: path); root.add_subapp('/sheets/', app)
    async def go(req): raise web.HTTPFound('/sheets/#local')
    root.router.add_get('/', go)
    app['preload']('local')                       # start reading right away; the page shows progress
    print('rvt-sheets: %s\n  open http://%s:%d/sheets/#local   (Ctrl-C to stop)' % (path, a.host, a.port), flush=True)
    web.run_app(root, host=a.host, port=a.port, print=None)


if __name__ == '__main__': main()
