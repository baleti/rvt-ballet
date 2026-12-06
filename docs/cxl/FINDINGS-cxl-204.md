# cxl-204-rvt-judge1-mutation

Each of the 31 mutation cases checks the expected result on the original
source, then repeats the same observation on an in-memory source copy with
one replacement. Each replacement matches exactly once. A mutant must
produce a different observation without raising an exception. Element
hashes come from `random.Random(204)`. The suite uses synthetic report text
and doubles for the expectation oracle and VM guest.

## Conditions killed

| Function | Conditions checked |
| --- | --- |
| `parse` (8) | Successful result marker, both compare counters zero, bounding-box count present, corruption marker absent, repair dialog absent, warning filter, frame readback prefix, parameter readback prefix. |
| `verdict` (11) | Nonempty control dump, clean control open, clean output open, bounding-box count relative to the control, new dialog rejection, new non-warning failure rejection, failed readback rejection, required addition present, allowed deletion, control-volatile hash difference, allowed addition. |
| `verdict` generated block (4) | Two extra IDs per shifted ID, first extra ID immediately after the original maximum, contiguous extra IDs, matching generic hash. |
| `classify_extra` (5) | Twin hash equals output for a dependent, usable twin required for a transient, settled hash equals control, twin hash equals settled hash, output class in the control noise floor. |
| `twin_string` (3) | Pipe rejected in a value, record separator rejected in a value, String parameter type supported. |

## Survivors and coverage limits

All 31 selected mutations were killed. These two predicates are redundant
under the inputs constructed by the judge, so deleting them alone yields
no behavioral counterexample through the normal caller.

- In `verdict`, `b[k] != gen_h` in the shifted-ID comprehension follows
  from `k in diff` and `a[k] == gen_h`.
- In `classify_extra`, the second-open hash differing from the first-open
  output hash follows from `rest` containing only first-open differences
  and the second-open hash matching the control. A direct call can violate
  the caller's invariant.

The suite did not attempt mutations of the CLI, VM transfer and retry
logic, cache reuse, or diagnostic formatting. VM and Revit behavior
remain unverified in this offline checkout.

## Confirmed bug

`judge_batch` can replace an untouched-elements FAIL with PASS after the
EXPLAIN probe finds that every **probed** shared ID is volatile in the
unedited control. Three strict xfails exercise the same promotion bug with
different unproven differences.

| Synthetic input | Expected | Actual | Severity |
| --- | --- | --- | --- |
| Shared ID 1 is proven volatile and undeclared ID 100 is missing from the output. | FAIL for the missing ID. | PASS after probing ID 1. | 1, damaged output accepted. |
| Shared ID 1 is proven volatile and undeclared ID 101 appears in the output. | FAIL for the new ID. | PASS after probing ID 1. | 1, damaged output accepted. |
| Shared IDs 1 through 21 differ, with only the first 20 proven volatile. | FAIL for the unproven difference at ID 21. | PASS after probing IDs 1 through 20. | 1, unproven output accepted with a false PASS. |
