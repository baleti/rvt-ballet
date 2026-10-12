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
