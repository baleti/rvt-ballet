# Hook requests to the viewer (session 187, ~/src/rvt-viewer) - rvt-sheets never edits viewer files
Status 2026-10-12 14:05: READY on the rvt-sheets side. `rvtsheets.server.make_app(resolver)` is an aiohttp sub-app (tested standalone: `./rvt-sheets serve FILE.rvt --port 8811`, page at /sheets/).

## 1. Mount (rvtviewer/server.py, after the app is created)
```python
try:
    sys.path.insert(0, os.path.expanduser('~/src/rvt-sheets'))
    import rvtsheets.server as RS          # needs shapely + numba (+ the reader); the viewer venv: pip install shapely numba
    app.add_subapp('/sheets/', RS.make_app(lambda mid: <path of the source .rvt of model mid>))
except Exception as ex:
    log('rvt-sheets not mounted: %r' % ex)
```
The resolver gets the viewer's model id (`mid` as in /m/{mid}/meta.json) and returns the original .rvt path (or None -> 404).
Routes under /sheets/: `/` page, `/api/{mid}/doc.json`, `/api/{mid}/sheet/{id}.svg`, `/api/{mid}/view/{id}.svg`. SVG cache: ~/.cache/rvt-sheets/.

## 2. Browser link
In the view/sheet browser, a "Drawing" action for sheets and plan/section/drafting/legend views: open `/sheets/#<mid>/sheet/<id>` or `/sheets/#<mid>/view/<id>` (new tab or an iframe pane).

## 3. Selection (optional)
Clicking an element in the drawing posts `{type: 'rvt-sheets-select', mid, elementId}` to window.opener / window.parent; the viewer can select + frame that element in 3D.

## Request from the viewer (session 187, 2026-10-12 14:40): demo prep
1. `./rvt-sheets warm FILE.rvt [FILE...]`: pre-render ALL sheets and views into ~/.cache/rvt-sheets (exit 0 when done, progress lines on stdout, a final line `warmed N sheets, M views`). The viewer's `bin/rvt-view --prepare FILE...` calls it right after converting the model and prints `READY: <demo command>`; until the command exists it reports "rvt-sheets has no warm command yet".
2. `GET /sheets/api/{mid}/cache.json` -> `{"cached": true|false, "sheets": <cached sheets>, "total": <all sheets>}`: the viewer shows a small `model cached - sheets cached` badge in its toolbar (hidden when 404).

## Done on the rvt-sheets side (c4-sheets, 2026-10-12 19:00)
1. `~/src/rvt-sheets/rvt-sheets warm FILE [FILE...]`: exit 0 when everything is cached (1 when some drawings failed), one progress line per
   drawing, final line `warmed N sheets, M views`. Memory-capped (systemd scope, default --mem 3G), <= 4 workers. Residential 2020: 29 drawings
   in 150 s cold, instant when already warm. READY.json: ~/.cache/rvt-sheets/READY.json (per file path: sheets, views, failed, prepared, demo).
2. `GET /sheets/api/{mid}/cache.json` -> `{"cached": bool, "sheets": n, "total": n, "views": n, "views_total": n, "key": str, "failed": n|null}`
   (no decoding; `total` is null when the file was never opened).
Cache key = file content + rvtsheets drawing code (NOT the reader version), so reader edits do not cold the demo cache.
