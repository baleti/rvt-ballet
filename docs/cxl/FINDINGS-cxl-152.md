# CXL-152 Revit expectation checker documentation audit

The existing `tests/` directory contained only an empty `conftest.py`.
There were no direct tests for `run`, `parse_loc`, `parse_par`, or
`evaluate`. The new suite calls all four directly and exercises the CLI and
the one-open judge's use of `evaluate`. Project and cache contents live in
memory. The guest process and retry clock are simulated.

## False, stale, or incomplete claims

| Function or scope | Claim | Observed behavior |
| --- | --- | --- |
| Module docstring / `evaluate` | Parameter values compare exactly. | Numeric equality uses a strict absolute tolerance of `1e-6`. A stored double of `0.000000999` passes against zero. Storage numbers also go through float conversion, which can lose integer precision. |
| Module docstring / `evaluate` | Parameters compare as the API storage value. | `Shown` and `Changed` compare the displayed field. A shown name can match while the numeric storage value differs. String expectations compare UTF-16 units or the long-string length and digest fields. |
| Module docstring / `evaluate` | Strings compare by UTF-16 code units. | Short strings do. For `LONG`, the digest is UTF-16LE but the length is Python's code-point count. A value of 300 supplementary characters is accepted with `len=300` and rejected with `len=600` even when both carry the correct digest. |
| `run` docstring | The default is four tries, 90 seconds apart. | The default is six attempts. Delays are 90, 180, 270, 360, 450, and 540 seconds, including the sleep after the final attempt. The delay caps at 600 seconds with larger attempt counts. |
| `run` docstring | Every successful readback is cached, so a rerun repeats only failed sessions. | A successful `RESULT ok` with no `RB ` substring returns normally but is uncached and repeats on rerun. The rerun claim holds when successful sessions contain actual readbacks and inputs remain unchanged. |
| `run` docstring | Cache key is file SHA-256 plus tool and IDs. | The key is one SHA-256 over the NUL-separated file bytes, tool, exact ID string, year, and optional C# source bytes. A path change alone still hits the cache when file content is identical. |
| `run` cache and crash comments | Only real readback lines are cached. Crashed or empty sessions never become cache hits or yield a `not read` verdict. | Ordinary missing-result crashes retry and exit 3 on exhaustion. A failed process can bypass that logic and populate the cache if its diagnostic contains both tested substrings. A subprocess timeout raises directly without a retry or verdict. |
| `evaluate` frame comment | Every basis vector must equal the source vector rotated about world Z. | The maximum compared component error must be less than `0.001`, so exact equality is unnecessary. A truncated output vector can also pass because `zip` compares only the supplied components. |
| `evaluate` Changed comment | Display text must differ and equal the supplied value when given. | A nonempty supplied value is enforced. An explicitly supplied empty string bypasses the target-value check. |

## Claims requiring evidence outside the checkout

| Function or scope | Claim | What the offline tests establish |
| --- | --- | --- |
| Module docstring / CLI | The viewer's SAVE AS result supplies the expectation list, the Revit API replays it in an offline guest, and IDs are local and intended for aggregate use only. | A synthetic list is accepted. The CLI passes exact local ID keys to the guest wrappers and emits per-item verdicts and aggregate counts. The viewer schema, real API execution, ID scope across real files, and intended downstream use require external evidence. |
| Module docstring / `run` timeout comment | A shared Revit VM is required, acquisition of its lock can take hours. | `run` invokes a subprocess with a configurable timeout, defaulting to 43,200 seconds. It contains no lock acquisition itself. Actual lock behavior and elapsed waits are not observable here. |
| `run` docstring | The checker needs two to four sessions and about half of VM starts fail in c6x-rvtmatrix. | The CLI dispatches two readback groups for a nonempty single-category list and four for a mixed list, before cache and retry effects. An empty list dispatches zero. Historical failure rates cannot be derived from synthetic runs. |
| `parse_loc` and `evaluate` comments / module docstring | The guest supplies `FamilyInstance.GetTransform()` basis vectors and stored coordinates in feet and rotations in degrees. `Location.Rotation` is not the world-Z angle of a tilted instance. `loc=noloc` denotes an existing element without a Location. | The parser preserves X/Y/Z basis order, raw feet and degree magnitudes, and the distinction between no location and missing. A synthetic tilted frame passes with a 90-degree world-Z transform and a separate 1-degree scalar rotation change. The actual Revit values, units emitted by the guest, and readback producer behavior require the guest. |
| Module docstring / `evaluate` | Guest string output is ASCII-safe. | Synthetic ASCII hex fields carry BMP and supplementary characters losslessly for short strings. The checker does not verify that actual guest output is ASCII, and this checkout has no guest producer to inspect or run. |
| `evaluate` docstring | The evaluator is shared by a one-open judge. | A synthetic verdict through `rvt_judge1.py` uses the shared evaluator and propagates its failure. The number of actual Revit opens is not measured offline. |

The tests also confirm per-expectation PASS/FAIL in input order and the CLI summary, the
`(npass, nfail)` return shape, absent-element semantics, display comparison
for ElementId parameters, nominal retry and cache behavior, and rotation
about world Z. `parse_par` has no docstring or inline comments. Its direct
test checks raw and display values, optional string metadata, and ignored
non-parameter records.

## Strict expected failures

| Function | Synthetic input | Expected versus actual | Severity |
| --- | --- | --- | --- |
| `run` | Nonzero subprocess exit with only `LOG: absent RB record and no RESULT ok marker` in stdout, followed by a valid response. | Should retry and return the valid response. It returns and caches the diagnostic as if it were a successful readback. | 1 (wrong session data returned silently) |
| `evaluate` | Correct world-Z rotated frame except its output X vector omits Z. | Should reject an incomplete frame. It returns PASS after checking only the overlapping components. | 1 (wrong verdict returned silently) |
| `evaluate` | `Changed` with display text Old -> New and an explicit empty target. | Should fail the target comparison. It passes because the empty value is treated like an omitted value. | 1 (wrong verdict returned silently) |
| `evaluate` | Stored ElementId `9007199254740993` against expected `9007199254740992`. | Should fail for distinct integer storage values. Float rounding makes them equal and it passes. | 1 (wrong verdict returned silently) |
| `evaluate` | 300 supplementary characters and a matching UTF-16LE SHA-256 with `len=600` UTF-16 units. | Should pass for a length expressed in the documented units. It fails against Python's length of 300. The actual guest's long-string length convention could not be verified offline. | 1 (wrong verdict returned silently for unit-count records) |
