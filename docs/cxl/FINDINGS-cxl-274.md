# cxl-274 fastquery sequence findings

| Severity | Function and synthetic input | Expected | Actual |
| --- | --- | --- | --- |
| 1 | `inflate_run` in forced zlib mode, with two valid deflate payloads and a flipped bit in the second gzip member's ISIZE trailer field | Flag the second member's offset in `bad_out` because its declared and decoded sizes differ | Returns both payloads and their decoded lengths with an empty damage list. The CRC still matches, so this damaged member is accepted. |
| 1 | `Engine.run` in serial mode, with a follow-up job whose second gzip member has a corrupted CRC | Add the worker's one damaged member to the query's damage total so follow-up damage is reported | Returns the job results while `_G["damaged"]` remains zero. The worker detected the CRC mismatch, but the follow-up pass drops its damage count. |

Both defects have strict xfail regressions. The engine tests use in-memory
partition streams and the serial engine. Decoder discovery uses a simulated
loader, so results are independent of the system's libdeflate installation.
The CLI retry test replaces the query body and sleep to exercise the real
retry and output logic with deterministic outcomes. The owner-map test uses
NumPy when available, and descriptor counts require Linux procfs.
