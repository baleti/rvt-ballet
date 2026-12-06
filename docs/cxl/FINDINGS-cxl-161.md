# cxl-161 CLI performance findings

The inputs use random.Random(161) for names and payloads, with the fixed CFB
signature where a header is needed. All file contents and metadata are held in
memory. The CLI runs with stubbed conversion and server boundaries. These
figures characterize CLI orchestration and cache lookup. They exclude physical
I/O, delegated converter and query work, process startup, and browser launch.

Times are the minimum of three perf_counter samples at n, 2n, 4n, and 8n.
Each size also gets a separate tracemalloc run. The peak limits round up from
three times the largest measured peak per unit across the four sizes, with
rounding for run-to-run variation. The unit is a file, directory, or cache
entry, except for convert, where it is one source byte. Setup and correctness
assertions are outside the measurement.

| Workload | n | Time (ms) at n / 2n / 4n / 8n | 8n/n | Peak bytes at n / 2n / 4n / 8n | Limit (bytes/unit) |
| --- | ---: | --- | ---: | --- | ---: |
| normalize_argv, implicit open | 16384 | 0.108 / 0.223 / 0.611 / 1.208 | 11.23 | 262216 / 524360 / 1048648 / 2097224 | 49 |
| main convert, capped wrapper | 4096 | 0.459 / 0.380 / 0.357 / 0.417 | 0.91 | 25375 / 25623 / 25293 / 25419 | 19 |
| main serve, explicit directories | 512 | 0.910 / 1.453 / 2.513 / 4.331 | 4.76 | 199586 / 368635 / 746593 / 1468169 | 1200 |
| main open, current cache hits | 256 | 2.304 / 4.140 / 8.106 / 15.689 | 6.81 | 128613 / 263604 / 489340 / 992440 | 1700 |
| prepare, cached models | 256 | 2.415 / 5.160 / 10.849 / 20.443 | 8.47 | 118755 / 242627 / 490979 / 987779 | 1500 |
| best_cached, one lookup | 128 | 0.600 / 1.269 / 2.581 / 5.381 | 8.96 | 3876 / 4900 / 6948 / 11049 | 100 |
| main open, half invalid | 512 | 4.850 / 14.704 / 46.417 / 259.029 | 53.41 | 174005 / 353092 / 752818 / 1609788 | 1200 |
| main open, half oversized | 2048 | 20.765 / 63.324 / 217.669 / 864.690 | 41.64 | 523053 / 1151676 / 2143941 / 4145844 | 900 |
| main open, same-basename older cache hits | 64 | 14.157 / 53.390 / 226.538 / 853.841 | 60.31 | 53077 / 81882 / 125957 / 254748 | 2600 |

## Quadratic cases

All three are performance defects. Each test expects an 8n/n ratio below 20
and marks only the scaling assertion as a strict expected failure. The
observed peak allocations remained within their linear limits.

- In main's invalid-input filter, alternate invalid headers with valid files
  that have current cache hits. The filter rebuilds the rejected-path set for
  every input, which takes O(files * rejected) time.
- In main's size filter, alternate oversized files with files that have
  current cache hits. The filter checks each path against a list of oversized
  paths, which takes O(files * oversized) time.
- In main's older-cache fallback, open files from different directories with
  the same basename, no current cache entry, and one complete older entry per
  file. Each best_cached call scans the whole cache and reads every matching
  summary. This takes O(files * cache entries) time. One best_cached lookup
  scales linearly. The implicit cache discovery branch of serve also sorts
  names, so its sort has an O(entries log entries) worst case. The serve
  benchmark uses explicit directories.

## Correctness

- Severity 1, ensure. With force=False and an existing meta.json whose
  phase is "error", expect conversion to run and replace the failed cache.
  Instead ensure returns the failed cache directory as a hit and never calls
  the converter. This silently hands the caller an unusable conversion. The
  test records the expected rebuild as a strict expected failure.
- best_cached documents a matching source mtime. A summary with no mtime is
  accepted if its source path and size match and its phase is done. The test
  asserts that behavior. The metadata alone cannot establish freshness for
  such an entry.
