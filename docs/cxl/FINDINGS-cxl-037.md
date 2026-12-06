# cxl-037 infocli findings

## Diff accepts an unrequested full-record addition

- **Functions** `main`, via `_diff` and `_ops`.
- **Input** `diff before.rvt after.rvt --all-records --ops ops.json --json`
  with identical element headers. The requested width change on record 10
  occurs, and the second decoder result also contains a new auxiliary record
  with ID 20 that is absent from the header arrays.
- **Expected** Exit 1 because the full-record diff contains a change outside
  the requested operations.
- **Actual** Exit 0. The JSON reports `all_records.only_b = 1` while
  `unexpected = 0`. With `--ops`, the exit calculation skips the full-record
  addition and removal counts. The operation matcher only checks changed
  fields in records that appear in both inputs.
- **Severity 1** An exact-edit check can silently certify an unexpected record
  addition. The strict xfail uses stand-in decoder results to exercise the
  CLI's comparison logic.
