# cxl-039-stable-typefuzz

The tests use seeded synthetic data, a two-second POSIX timer per call, and an
audit hook that checks mutation paths during calls. Quiet waits use a fixed clock
and an injected sleep callback. Cases distinguish documented domain exceptions
from direct Python and OS input errors at low-level boundaries.

| ID | Severity | Function and input | Expected and actual |
| --- | --- | --- | --- |
| F1 | 2 | `side_files`, `wait_quiet`, `guard`, `snapshot` with the bytes encoding of an existing Unicode path | Byte paths should work like text paths or be rejected at entry. Directory scanning raises an internal `TypeError` when it concatenates a text prefix and the bytes basename. |
| F2 | 2 | `snapshot` with `None`, a list, a huge or negative integer, or NaN as its source path | Expected an input diagnostic or the snapshot error boundary. A raw `TypeError` escapes path normalization. |
| F3 | 2 | `wait_quiet` and `guard` with `None`, a list, NaN, or integer path `-1` | Expected a clean rejection such as `InUse`. The first three fail inside `stat`. For `-1`, an `OSError` from `stat` is replaced by a `TypeError` while building the `InUse` message. |
| F4 | 1 | `sample_hash` in full-hash mode with a negative size or NaN on a nonempty file | Expected rejection of the invalid size. It silently returns the digest of an empty input. |
| F4 | 2 | `sample_hash` in sampled mode and `_zero_blocks` with malformed sizes such as NaN, text, or an integer above the OS offset range | Expected rejection at the size boundary. Arithmetic or `pread` leaks `TypeError` or `OverflowError`. The offset helper itself produces invalid spans for negative lengths and NaN. |
| F5 | 1 | `side_files` with an existing fresh marker and NaN for `now` or `within` | Expected the marker or an explicit rejection of the invalid time window. It returns an empty list. |
| F5 | 2 | `side_files` with nonnumeric `now` or `within`, such as a list | Expected rejection at entry. The first matching directory entry triggers a subtraction or comparison `TypeError`. |
| F6 | 1 | `wait_quiet` with NaN for `quiet` and a file modified one second ago | Expected `InUse` or rejection of the nonfinite period. It returns a file stamp because the age comparison is false. |
| F6 | 2 | `wait_quiet` with malformed `retries` or nonempty text/bytes for `quiet` | Expected rejection at entry. A `TypeError` escapes from range construction or an age comparison. |
| F7 | 2 | `sweep_stale_snapshots` with a populated bytes base path or a nonnumeric `max_age` | Expected consistent handling or clean rejection. Prefix or age comparisons raise an internal `TypeError`. |
| F8 | 2 | `run` with a nontext argv item or a bytes argv sequence | Expected an argument diagnostic (status 2) without invoking the callback. Option parsing raises `AttributeError` or `TypeError`. |
| F9 | 1 | `Fingerprint.diff` with only the first two fields of an otherwise matching fingerprint | Expected a shape error or a reported difference. The zip stops early and the comparison silently reports no differences. |
| F10 | 2 | `snapshot` with malformed `attempts`, `chunk`, or a truthy non-callable `log` | Expected rejection at the argument boundary. A range, read, or callback operation raises a raw type or overflow error. |
| F11 | 1 | `cfb_check` and `snapshot` with a synthetic CFB whose first directory sector is marked ENDOFCHAIN in the header | Expected `Damaged`. The check skips directory validation, and the snapshot writes and yields a copy of the damaged container. |

The findings describe the synthetic cases exercised here. Tests marked as strict
expected failures will report an unexpected pass when the corresponding behavior
is corrected.
