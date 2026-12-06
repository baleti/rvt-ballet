# Brief: bring the revit-ballet commands to rvt-ballet (DataGrid + filter widget)

Requested by Daniel via the UI session (branch ui-199, remote-host ~/src/rvt-ballet). Intent: revit-ballet (the Revit add-in, ~/src/revit-ballet, 281 files in commands/) has a large set of
commands; most of the list-style ones (SCV and friends: pick a view / sheet / level / element from a list and act on it) are a WinForms DataGrid with a filter box on top. Reimplement the same
thing once, as a reusable web component in rvt-ballet (the stack here is plain JS modules + three.js, served by rvtballet/server.py), and then add the commands on top of it.

## What to build
1. **Generic DataGrid + filter widget** (new files, e.g. web/datagrid.js + CSS in ballet-ui.css): virtualised rows (14k+ rows must scroll smoothly), sortable and re-orderable/hideable columns,
   multi-select, keyboard first (type to filter, arrows, Enter = run, Esc = close), opens as a centred dialog like web/recent.js / the shortcuts dialog (global menu entries are in web/appmenu.js).
2. **Filter box speaking the canonical query DSL**: grammar in ~/.config/docs/query-dsl.md, reference implementation in revit-ballet core/Filtering/FilterQueryParser.cs + RowFilter.cs (65 tests in core/tests);
   port to JS (one module, ideally shared with the picker consumers) and port the tests. Old syntax (a b, a || b, !a, "a b", e"x", a*b, >50, $col:val, $col, 2$col, #set) is documented in revit-ballet readme.org.
3. **Commands on top**: first the read-only ones that make sense in a viewer (select/switch/open view, sheet, level, filter-by-category, isolate/hide sets, select all in view, selection sets...).
   Classify all 281 commands as: implementable now / needs a new viewer feature / needs the edit pipeline (remote-host pending-edit work) / not applicable to a read-only viewer; write the table to docs/.
4. Register commands in the existing places: the global menu (web/appmenu.js, MENUS), the Revit shortcut table (web/revit-shortcuts.json + web/shortcuts.js IMPL; GUID-only custom shortcuts such as SCV, WRD, STV
   have no names yet: map GUID -> command class from revit-ballet), and the command line (do NOT edit the command-line block in app.js; add a verb through a document-level capture keydown like web/recent.js does, or ask Daniel).

## Constraints (same as the UI session)
- Branch from ui-199 (or ui-199-shortcuts once merged); commit locally, never push; no client names or private paths in anything committed; Autodesk samples only (~/rvt-research/corpus).
- Never open test windows on the active Hyprland workspace: Hyprland exec rule into workspace 178 only, never focus-stealing; no em dashes in any text.
- Coordinate with c6x-shortcuts (web/shortcuts-viewer.js, branch ui-199-shortcuts) and c6x-guiedit (remote-host: edit commands, save.js, server.py, aliases.py): do not touch their files.
- Existing building blocks: window.__winsel.setSelection, window.__rbCmd(line), S.meta (elements, levels, views, sheets), /api/m/<id>/el/<i>.
