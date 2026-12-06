# cxl-348-rvt-expect-check-sequence

## Severity 1 findings

- `run` caches a successful session containing only the diagnostic
  `INFO No RB lines produced` followed by `RESULT ok`. The next identical call
  should start a new session and return its readback. It instead returns the
  cached diagnostic without invoking the subprocess because the diagnostic
  contains the substring `RB `. Covered by
  `test_diagnostic_is_not_cached_as_readback` (strict xfail).
- `evaluate` silently accepts a damaged rotation readback. For a 90-degree
  rotation about Z with an identity original frame and otherwise correct
  output, a truncated output basis vector `Z=0,0` should fail verification. The
  parsed result produces one pass and zero failures because the component
  comparison stops at the shorter vector. Covered by
  `test_rotation_rejects_truncated_basis` (strict xfail).

## Test scope

The sequences use generated inputs and a stubbed VM subprocess. They cover
cache changes and resets, retry and timeout behavior, parsing and verdicts,
module state, and Linux file descriptor counts. The retry sequence asserts
the implemented default of six tries. The `run` docstring says four.
