#!/usr/bin/env python3
"""Benchmark a text-extraction CLI over a file set: wall time, peak RSS, files/min, per format version.
Aggregate output only (no file names).  Usage:
  bench.py --tool dwg2text|rvt2text --files LIST.txt [--per-version N] [--max-mb M] [--cmd "python3 dwg2text.py {f} --jsonl"] [--out out.json]
"""
import argparse, os, sys, time, json, subprocess, resource, statistics, collections

def version_of(path):
    with open(path, 'rb') as fh:
        h = fh.read(6)
    if h[:2] == b'AC':
        return h.decode('ascii', 'replace')
    if h[:4] == b'\xd0\xcf\x11\xe0':   # OLE: Revit; version from the file is read by the tool, bucket by dir/year below
        return 'rvt'
    return 'unk'

def run(cmd):
    t = time.perf_counter()
    p = subprocess.Popen(cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    _, st, ru = os.wait4(p.pid, 0)
    wall = time.perf_counter() - t
    rc = os.waitstatus_to_exitcode(st)
    return wall, ru.ru_maxrss / 1024.0, ru.ru_utime + ru.ru_stime, rc

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--tool', required=True)
    ap.add_argument('--files', required=True)
    ap.add_argument('--per-version', type=int, default=6)
    ap.add_argument('--max-mb', type=float, default=40)
    ap.add_argument('--cmd')
    ap.add_argument('--bucket', default='version', help='version | parent (bucket by parent dir name)')
    ap.add_argument('--out')
    a = ap.parse_args()
    cmd = a.cmd or {'dwg2text': 'python3 dwg2text.py "{f}" --jsonl', 'rvt2text': 'python3 rvt2text.py "{f}"'}[a.tool]
    files = [l.strip() for l in open(a.files) if l.strip()]
    buckets = collections.defaultdict(list)
    for f in files:
        if os.path.getsize(f) > a.max_mb * 1048576:
            continue
        k = version_of(f) if a.bucket == 'version' else os.path.basename(os.path.dirname(f))
        if len(buckets[k]) < a.per_version:
            buckets[k].append(f)
    res = {}
    for k in sorted(buckets):
        rows = [run(cmd.format(f=f)) + (os.path.getsize(f),) for f in buckets[k]]
        walls = [r[0] for r in rows]; tot = sum(walls)
        res[k] = {'n': len(rows), 'wall_total_s': round(tot, 2), 'wall_median_s': round(statistics.median(walls), 3),
                  'wall_max_s': round(max(walls), 2), 'peak_rss_mb_max': round(max(r[1] for r in rows)),
                  'cpu_s': round(sum(r[2] for r in rows), 2), 'mb_total': round(sum(r[4] for r in rows) / 1048576, 1),
                  'files_per_min': round(60 * len(rows) / tot, 1), 'rc': dict(collections.Counter(r[3] for r in rows))}
        print(a.tool, k, json.dumps(res[k]), flush=True)
    if a.out:
        json.dump({'tool': a.tool, 'cmd': cmd, 'when': time.strftime('%F %T'), 'results': res}, open(a.out, 'w'), indent=1)

main()
