# cxl-164 stable benchmarks

The benchmarks take the minimum of three warmed `time.perf_counter`
measurements at each size. Fast operations are timed in fixed-size batches and
reported per call. A separate call measures `tracemalloc` peak, excluding
input construction. The memory cap is three times the largest observed
peak per input unit for each workload, rounded up to a whole byte. The timing
limit is an 8n/n ratio below 20, with the largest operation below 3 seconds.

CFBs are built in memory with seeded random stream payloads and exercised
through synthetic files in pytest's temporary directories. The stream doubles
from 256 KiB to 2 MiB. Including CFB metadata, the four files are 265728,
529920, 1058304, and 2115072 bytes. Guard and snapshot run the real quiet
checks with settle sleep disabled. Snapshot uses a 64 KiB copy chunk and
controlled free-space reporting. Traced memory excludes filesystem cache and
snapshot storage.

| Entry point and input | Time at n, 2n, 4n, 8n (ms) | 8n/n | Peaks at n, 2n, 4n, 8n (bytes) | Cap (bytes per unit) |
| --- | --- | ---: | --- | ---: |
| Sampled fingerprint, CFB bytes | 0.231, 0.228, 0.228, 0.229 | 0.99 | 131834, 131834, 131834, 131858 | 2 |
| Full fingerprint, CFB bytes | 0.353, 0.699, 1.462, 3.120 | 8.84 | 8389201, 8389201, 8389201, 8389201 | 95 |
| cfb_check, CFB bytes | 0.088, 0.083, 0.089, 0.098 | 1.11 | 67200, 67232, 67296, 67424 | 1 |
| guard, CFB bytes | 0.522, 0.557, 0.617, 0.559 | 1.07 | 132683, 132683, 132683, 132683 | 2 |
| snapshot, CFB bytes | 0.987, 1.004, 1.236, 1.410 | 1.43 | 395823, 395823, 395823, 395823 | 5 |
| side_files, directory entries | 0.032, 0.056, 0.107, 0.214 | 6.75 | 9139, 17651, 34771, 69619 | 220 |
| wait_quiet, directory entries | 0.032, 0.059, 0.112, 0.234 | 7.27 | 9395, 17907, 35027, 69875 | 220 |
| run, path arguments with quiet disabled | 0.704, 1.670, 3.345, 6.737 | 9.57 | 19162, 31394, 58194, 113058 | 3600 |
| run, path arguments plus shared directory entries | 4.023, 14.385, 52.212, 210.747 | 52.38 | 30085, 58605, 117941, 238085 | 45 |

The directory tests use 128 to 1024 unrelated neighbors and one target.
They exercise enumeration and filtering. Sorting matching fresh names in
`side_files` can add O(k log k) work for k matches. The CFB timings cover
packed FAT sectors whose used entries end near the end of each sector.
The range stays within the header DIFAT and above the sampled-hash cutoff.
Full hashing requests an 8 MiB read buffer even for the smallest input,
which accounts for its higher traced peak.

## Quadratic runtime

With positive quiet time and old, stable files, `run` enters one guard
per path argument. Each guard invokes `wait_quiet`, which scans the entire
directory via `side_files`. For A arguments in a shared directory containing
D entries, this is O(A * D). The reproducer passes the same small synthetic
file 16, 32, 64, and 128 times and supplies 128 unrelated names per argument
through an in-memory directory listing. Each scan copies and filters the
listing. Scaling both dimensions by 8 produced a 52.4x time increase
against the expected limit of 20x. Peak memory stayed within the linear cap.
The ratio assertion is a strict expected failure.

## Damage accepted by cfb_check

Severity 1. The test builds a CFB whose first stream sector is present, then
sets its FAT successor to the first sector ID beyond EOF. The expected
result is `Damaged`. The actual result is successful return because the
checker bounds the index of the last occupied FAT entry and skips validation
of the successor IDs stored in the FAT. The rejection test is a strict
expected failure.
