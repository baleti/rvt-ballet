#!/usr/bin/env python3
"""Generate web/command-index.json for command-line completion: one entry per revit-ballet command class
(IExternalCommand) with description (XML doc summary, else the decamelized name), Input / Output (CommandMeta / CommandOutput attributes,
the same columns as the InvokeAddinCommand DataGrid) and its keyboard codes (web/revit-ballet-shortcuts.json).
usage: tools/gen_command_index.py [revit-ballet checkout, default ~/src/revit-ballet]"""
import json, os, re, sys
root = os.path.expanduser(sys.argv[1] if len(sys.argv) > 1 else '~/src/revit-ballet')
here = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'web')
codes = {}
try:
    for k, v in json.load(open(os.path.join(here, 'revit-ballet-shortcuts.json'))).items():
        if not k.startswith('_'): codes.setdefault(v, []).append(k)
except Exception: pass
def words(n): return re.sub(r'(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])', ' ', n)
out = []
for f in sorted(os.listdir(os.path.join(root, 'commands'))):
    if not f.endswith('.cs'): continue
    s = open(os.path.join(root, 'commands', f), encoding='utf-8-sig', errors='replace').read()
    for m in re.finditer(r'((?:[ \t]*///[^\n]*\n)*)((?:[ \t]*\[[^\]\n]*\]\s*\n)*)\s*public\s+(?:partial\s+)?class\s+(\w+)\s*:\s*([^\n{]*)', s):
        doc, attrs, name, bases = m.groups()
        if 'IExternalCommand' not in bases: continue
        inp = re.search(r'\[CommandMeta\("([^"]*)"', attrs); outp = re.search(r'\[CommandOutput\("([^"]*)"', attrs)
        sm = re.search(r'<summary>(.*?)</summary>', re.sub(r'\n\s*///', ' ', doc), re.S)
        desc = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', sm.group(1))).strip() if sm else ''
        out.append({'name': name, 'desc': desc or words(name).capitalize(), 'in': inp.group(1) if inp else '', 'out': outp.group(1) if outp else '', 'codes': codes.get(name, [])})
json.dump(out, open(os.path.join(here, 'command-index.json'), 'w'), indent=0)
print(len(out), 'commands;', sum(1 for c in out if c['in']), 'with input;', sum(1 for c in out if c['out']), 'with output;', sum(1 for c in out if c['codes']), 'with codes')
