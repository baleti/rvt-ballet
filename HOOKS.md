# Hook requests to the viewer (session 187, ~/src/rvt-viewer) - rvt-sheets never edits viewer files
Status: OPEN (2026-10-12). Nothing is needed yet; these are the planned integration points, to be confirmed once rvtsheets.server exists.
1. Mount: in rvtviewer/server.py, if `import rvtsheets.server` succeeds (sys.path += ~/src/rvt-sheets), `app.add_subapp('/sheets/', rvtsheets.server.make_app(model_dir_resolver))`
   where model_dir_resolver(mid) -> path of the source .rvt for model id `mid` (the viewer knows it from its model cache).
2. Browser: in the view/sheet browser, a "Drawing" action on sheets and 2D views opening `/sheets/#<mid>/sheet/<id>` or `/sheets/#<mid>/view/<id>`.
3. Optional: selecting an element in the drawing posts `{mid, elementId}` to the viewer page (window.postMessage) so the 3D view can highlight it.
