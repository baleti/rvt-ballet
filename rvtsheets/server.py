"""aiohttp sub-application serving sheets and 2D views as SVG.
Mount in another aiohttp app:   app.add_subapp('/sheets/', make_app(resolver))   where resolver(mid) -> path of the .rvt for model id `mid`
Standalone:                     python -m rvtsheets.server FILE.rvt [--port 8810]   (model id 'local')
Routes (relative to the mount point):
  GET  /                         page (web/index.html): sheet + view browser, SVG viewer with pan/zoom
  GET  /api/{mid}/doc.json       sheets (number, name, viewports) and drawable views (id, name, kind, scale)
  GET  /api/{mid}/sheet/{id}.svg full sheet (title block, viewports, titles)
  GET  /api/{mid}/view/{id}.svg  one view at its scale
SVGs are cached in ~/.cache/rvt-sheets/<file hash>/ keyed by the file stamp and the rvtsheets code stamp."""
import os, sys, json, hashlib, asyncio, glob, functools
from concurrent.futures import ThreadPoolExecutor
from aiohttp import web

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(os.path.dirname(HERE), 'web')
CACHE = os.environ.get('RVT_SHEETS_CACHE', os.path.expanduser('~/.cache/rvt-sheets'))
_pool = ThreadPoolExecutor(1)                 # one drawing job at a time (memory)


def code_stamp():
    h = hashlib.md5()
    for f in sorted(glob.glob(os.path.join(HERE, '*.py'))): h.update(open(f, 'rb').read())
    return h.hexdigest()[:8]


class Model:
    def __init__(self, path):
        self.path = path; self._dec = None; self._doc = None; self._drawer = None
        st = os.stat(path)
        self.key = hashlib.md5(('%s|%d|%d|%s' % (path, st.st_size, int(st.st_mtime), code_stamp())).encode()).hexdigest()[:16]
        self.dir = os.path.join(CACHE, self.key); os.makedirs(self.dir, exist_ok=True)

    def load(self):
        if self._doc is None:
            from .decode import Decoder
            from .viewdraw import ViewDrawer
            self._dec = Decoder(self.path); self._doc = self._dec.doc(); self._drawer = ViewDrawer(self._dec, self._doc)
        return self._dec, self._doc

    def summary(self):
        dec, doc = self.load()
        sheets = [{'id': s['id'], 'number': s.get('sheetNumber'), 'name': s.get('name'),
                   'views': [vp['view'] for vp in s['viewports'] if vp['view'] in doc['views']]} for s in doc['sheets'].values()]
        views = [{'id': v['id'], 'name': v['name'], 'kind': v['kind'], 'scale': v.get('scale')} for v in doc['views'].values()
                 if not v.get('template') and v.get('kind') in ('plan', 'section', 'drafting', 'legend', '3d') and v.get('name')]
        return {'file': os.path.basename(self.path), 'sheets': sorted(sheets, key=lambda s: str(s['number'])), 'views': sorted(views, key=lambda v: (v['kind'], v['name']))}

    def svg(self, kind, eid):
        fn = os.path.join(self.dir, '%s_%d.svg' % (kind, eid))
        if os.path.exists(fn): return open(fn).read()
        dec, doc = self.load()
        if kind == 'sheet':
            from .compose import sheet_svg
            s = sheet_svg(dec, eid, doc, self._drawer, log=lambda *a: None)
        else:
            from .viewsvg import view_svg
            v = doc['views'][eid]
            s = view_svg(self._drawer.draw(eid), v.get('scale') or 100)
        open(fn + '.tmp', 'w').write(s); os.replace(fn + '.tmp', fn)
        return s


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
    async def doc(req): return web.json_response(await run(model(req.match_info['mid']).summary))
    async def sheet(req): return web.Response(text=await run(model(req.match_info['mid']).svg, 'sheet', int(req.match_info['id'])), content_type='image/svg+xml')
    async def view(req): return web.Response(text=await run(model(req.match_info['mid']).svg, 'view', int(req.match_info['id'])), content_type='image/svg+xml')

    app = web.Application()
    app.router.add_get('/', index)
    app.router.add_get('/api/{mid}/doc.json', doc)
    app.router.add_get('/api/{mid}/sheet/{id}.svg', sheet)
    app.router.add_get('/api/{mid}/view/{id}.svg', view)
    app.router.add_static('/static/', WEB, follow_symlinks=False)
    return app


def main():
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('file'); ap.add_argument('--port', type=int, default=8810); a = ap.parse_args()
    path = os.path.abspath(a.file)
    root = web.Application(); root.add_subapp('/sheets/', make_app(lambda mid: path))
    async def go(req): raise web.HTTPFound('/sheets/#local')
    root.router.add_get('/', go)
    print('rvt-sheets: http://127.0.0.1:%d/sheets/#local' % a.port)
    web.run_app(root, host='127.0.0.1', port=a.port, print=None)


if __name__ == '__main__': main()
