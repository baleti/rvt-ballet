# cxl-347-rvt-expect-check-boundary

Severity 1 means a silent wrong verdict. Severity 2 means an exception interrupts the check before it can give a verdict.

| Severity | Function and input | Expected | Actual |
| --- | --- | --- | --- |
| 1 | `evaluate`, Integer expectation `2**53` or `2**63` with readback one larger | FAIL because the stored integers differ | PASS because converting both values to float erases the difference |
| 1 | `evaluate`, zero-degree frame rotation with a three-component source X vector and output X vector `1,0` or `1,0,0,99` | FAIL because the output frame has an invalid vector width | PASS because `zip` drops the unmatched component |
| 1 | `evaluate`, zero-degree frame rotation with output X vector `1,nan,0` | FAIL because the frame contains a nonfinite component | PASS because `max` retains zero when it encounters a later NaN |
| 1 | `evaluate`, LONG string of 70 supplementary characters with matching UTF-16 hash and a guest length of 140 UTF-16 units | PASS because length and hash describe the expected UTF-16 data | FAIL because Python counts 70 code points |
| 2 | `evaluate`, numeric parameter expectation `10**309` with a readback of zero | FAIL or a controlled refusal | `OverflowError` escapes from `float(e['value'])` |
| 2 | `evaluate`, fallback rotation with a readback angle of positive or negative infinity | FAIL or a controlled refusal | `math.remainder` raises `ValueError` |
| 2 | `evaluate`, frame rotation with source X vector `1,0` | FAIL or a controlled refusal | Access to the third component raises `IndexError` |

The LONG finding assumes guest lengths are UTF-16 code-unit counts. The guest readback source and Revit VM were unavailable in this checkout, so the producer's convention remains unverified.

## Sweep notes

- `run` defaults to six attempts. Its docstring says four. The test records the implemented default, the 90-second backoff, and the 600-second cap with a fake sleep. The 43200-second default and configured timeout boundaries are checked at the subprocess call. This does not exercise operating-system timeout handling.
- Parser coverage includes decimal IDs and length tokens, location and frame components, and the UTF-16 comparison. The string sweep covers the supplementary-plane cutoff, surrogate bases, the 10-bit shift and mask, and the Unicode maximum. Out-of-domain code points are refused by Python's string constructor.
- Verdict coverage includes the absent-element sentinel, three axes, strict move and parameter tolerances of `1e-6`, both rotation tolerances of `1e-3`, the 360-degree period, diagnostic precision, and the 70-character diagnostic suffix. The CLI coverage checks summary counts and exit codes 0 and 1. The retry test covers exit code 3.
- Numeric subscripts in regex captures, coordinate vectors, parameter tuples, and CLI arguments are fixed protocol positions. Their values are exercised through parsed records, per-axis checks, and a synthetic CLI run. `python3`, SHA-256, and UTF-16 are program and format identifiers. The module has no sector or page sizes, struct formats, or floor divisions.
- All modeled files and cache entries are in memory. Large retry budgets exit after a few scripted responses. Large length tokens are tested as metadata without allocating corresponding strings.
