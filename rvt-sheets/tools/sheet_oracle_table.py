"""sheet_oracle_table.py CMP_DIR [--ledger FILE] [--md FILE] [--label TEXT]
Latest compare row per sheet from CMP_DIR/*.log (sheet_oracle_compare.py output, one file per <year>_<sample>) ->
markdown table (per file: sheets, identical, mean P/R, mean closeness, worst sheet) and, with --ledger, one JSON row per sheet appended
(set 'public sample', the Revit-made oracle kind pdf|png150, P, R, words, identical, closeness).
closeness (percent) = 100 * min(P, R, words_hit / words_revit); PNG oracles (Revit 2020/2021, no PDF API) have no words: min(P, R)."""
import sys, os, json, glob, time


def rows(cdir):
    out = {}
    for f in sorted(glob.glob(os.path.join(cdir, '*.log'))):
        key = os.path.basename(f)[:-4]
        for l in open(f, encoding='utf-8', errors='replace'):
            if l.startswith('{'):
                r = json.loads(l); out[(key, r['number'])] = r
    return out


def closeness(r):
    if r.get('P') is None: return None
    v = [r['P'], r['R']]
    if r.get('words_revit'): v.append(r['words_hit'] / r['words_revit'])
    return round(100 * min(v), 1)


NOTES = '<!-- notes -->'


def main(argv):
    cdir = argv[0]; R = rows(cdir)
    ledger = argv[argv.index('--ledger') + 1] if '--ledger' in argv else None
    md = argv[argv.index('--md') + 1] if '--md' in argv else None
    label = argv[argv.index('--label') + 1] if '--label' in argv else ''
    per = {}
    for (key, num), r in R.items(): per.setdefault(key, []).append(r)
    lines = ['| file (year_sample) | oracle | sheets | identical | mean P | mean R | mean words | mean closeness | worst sheet |', '|---|---|---|---|---|---|---|---|---|']
    tot = []
    for key in sorted(per):
        rs = [r for r in per[key] if r.get('P') is not None]; err = len(per[key]) - len(rs)
        if not rs: lines.append('| %s | | %d | | | | | | %d render errors |' % (key, len(per[key]), err)); continue
        kind = 'png150' if rs[0].get('ref') == 'png150' else 'pdf'
        cl = [closeness(r) for r in rs]; tot += cl
        wd = [r['words_hit'] / r['words_revit'] for r in rs if r.get('words_revit')]
        w = min(rs, key=closeness)
        lines.append('| %s | %s | %d%s | %d | %.3f | %.3f | %s | %.1f | %s %s (%.1f) |' % (key, kind, len(rs), ' (+%d err)' % err if err else '', sum(r.get('identical', False) for r in rs),
                     sum(r['P'] for r in rs) / len(rs), sum(r['R'] for r in rs) / len(rs), '%.3f' % (sum(wd) / len(wd)) if wd else '-', sum(cl) / len(cl), w['number'], w['name'][:24], closeness(w)))
    lines.append('')
    lines.append('ALL: %d sheets measured, %d identical, mean closeness %.1f percent %s' % (len(tot), sum(r.get('identical', False) for r in R.values()), sum(tot) / max(len(tot), 1), label))
    txt = '\n'.join(lines); print(txt)
    if md:
        # the table replaces only the file's head: everything from a '<!-- notes -->' line on (rules, gaps, history) is kept
        keep = ''
        if os.path.exists(md):
            old = open(md).read(); i = old.find(NOTES)
            if i >= 0: keep = '\n' + old[i:]
        open(md, 'w').write(txt + '\n' + keep)
    if ledger:
        with open(ledger, 'a') as fh:
            for (key, num), r in sorted(R.items()):
                if r.get('P') is None: continue
                fh.write(json.dumps({'ts': time.strftime('%Y-%m-%d %H:%M:%S'), 'set': 'public sample', 'file': key, 'year': int(key[:4]), 'sheet': num, 'name': r.get('name'),
                                     'oracle': 'png150' if r.get('ref') == 'png150' else 'pdf', 'revit': r.get('revit'), 'P': r['P'], 'R': r['R'], 'words_hit': r.get('words_hit'),
                                     'words_revit': r.get('words_revit'), 'identical': r.get('identical', False), 'closeness': closeness(r), 'code': r.get('code'), 'label': label}) + '\n')


if __name__ == '__main__': main(sys.argv[1:])
