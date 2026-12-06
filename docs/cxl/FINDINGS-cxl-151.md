# cxl-151 rvt_expect_check characterization

## Confirmed bug

- **Severity 1, false PASS from `evaluate`.** For a zero-degree rotation
  expectation, the original has the identity basis and the output reports
  `TF 7 X=1 Y=0 Z=0` with a 90-degree location rotation. `parse_loc` accepts
  the one-component vectors. The expected verdict is FAIL because the output
  lacks a complete basis for verification. The actual verdict is PASS with
  zero basis error because `zip` compares only the first component of each
  vector. The strict xfail records the expected rejection.

## Current behavior pinned by passing tests

- `run` defaults to six attempts on repeated no-port responses. Its
  docstring says four. It also waits 540 seconds after the sixth failure
  before printing the infrastructure message and exiting with code 3.
- `parse_loc` attaches a transform only if its `TF` line precedes the
  matching `RB` location line. Reversing the lines leaves `tf` as `None`.
  The guest writer's ordering guarantees could not be verified in this
  checkout.
- `evaluate` fails an absence expectation when an element exists in the
  original and the output readback has no record for its ID. The diagnostic
  reports `out: present` even though the output state is unknown.
- `evaluate` uses a strict absolute tolerance of `1e-6` for numeric
  parameters despite the module docstring describing exact comparison.
  With an expected value of zero, `0.0000005` passes and `0.000001` fails.
