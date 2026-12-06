#!/usr/bin/env python3
"""Map revit-ballet custom shortcuts (GUID-only in revit-shortcuts.json) to command classes.
Usage: gen_shortcut_map.py [revit-ballet/installer dir] > web/revit-ballet-shortcuts.json   -> {"SCV": "SelectByCategoriesInView", ...}"""
import re, sys, json, pathlib
d = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path.home() / "src/revit-ballet/installer")
addin = (d / "revit-ballet.addin").read_text()
cls = {m.group(2).lower(): m.group(1).rsplit('.', 1)[-1] for m in re.finditer(r"<FullClassName>([^<]+)</FullClassName>\s*<AddInId>([^<]+)</AddInId>", addin)}
out = {}
for f in sorted((d / "KeyboardShortcuts").glob("*.xml")):
    for m in re.finditer(r'CommandId="([0-9a-fA-F-]{36})"\s+Shortcuts="([^"]+)"', f.read_text()):
        c = cls.get(m.group(1).lower())
        if c:
            for s in m.group(2).split('#'): out[s] = c
print(json.dumps(dict(sorted(out.items())), indent=0))
