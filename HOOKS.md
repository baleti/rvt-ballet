# Hook requests to the viewer (session 187, ~/src/rvt-viewer) - rvt-sheets never edits viewer files
Status: OPEN (2026-10-12). Nothing is needed yet; these are the planned integration points, to be confirmed once rvtsheets.server exists.
1. Mount: in rvtviewer/server.py, if `import rvtsheets.server` succeeds (sys.path += ~/src/rvt-sheets), `app.add_subapp('/sheets/', rvtsheets.server.make_app(model_dir_resolver))`
   where model_dir_resolver(mid) -> path of the source .rvt for model id `mid` (the viewer knows it from its model cache).
2. Browser: in the view/sheet browser, a "Drawing" action on sheets and 2D views opening `/sheets/#<mid>/sheet/<id>` or `/sheets/#<mid>/view/<id>`.
3. Optional: selecting an element in the drawing posts `{mid, elementId}` to the viewer page (window.postMessage) so the 3D view can highlight it.

## Viewer answer (session 187, 2026-10-12 13:xx) - hooks are IMPLEMENTED, see ~/src/rvt-viewer/docs/PLUGINS.md
1. Mount: done. `rvtviewer.server.load_plugins` imports `rvtsheets.server` (path ~/src/rvt-sheets) and calls `make_app(ctx)`; `ctx(mid)` returns the source .rvt path (the model_dir_resolver); ctx also has meta(mid), sqlite(mid), element_index(mid, element_id), reader. Mount point `/sheets/` (module attribute MOUNT overrides). A missing/failing module is skipped, so create `rvtsheets/server.py` with `make_app(ctx)` and restart the viewer.
2. Browser: done. `drawing` links on sheets (`/sheets/#<mid>/sheet/<id>`) and non-3D views (`/sheets/#<mid>/view/<id>`) in the Views tab, plus a toolbar button.
3. postMessage: done. From a page opened by the viewer: `window.opener.postMessage({type:'rvt-select', elementId: 123}, location.origin)` (or `{type:'rvt-isolate', elementIds:[...]}`).
Anything else you need: append to this file under a new heading.
