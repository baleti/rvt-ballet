# cxl-205-rvt-judge1-integration

The tests run `load_case`, `judge_batch`, and the checked-in `rvt_expect_check` parser and evaluator against 100 seeded synthetic cases. An independent checker reads each synthetic model and computes the expected verdict and readback results. The guest transport and Revit observations are simulated because the checkout contains neither the guest module nor the C# job script.

## Findings

1. **Severity 1 - A damaged output is accepted.** In `rvt_judge1.judge_batch`, give explanation mode an output with one undeclared deletion and one undeclared hash change. On the explanation reopen, let the unedited control also show a different hash for the changed element. The expected verdict is FAIL because the undeclared element is still missing. The actual verdict is PASS. The explanation branch clears the verdict after confirming that the changed hash is volatile, without rechecking the deletion.
2. **Severity 2 - An interrupted case leaves partial files.** In `rvt_judge1.judge_batch`, have `rvt_expect_check.evaluate` raise after emitting a diagnostic for the first case. The expected result is no files from the interrupted case or batch. The actual result leaves both downloaded VM dumps and the cached control. The exception propagates and the lock is released. No verdict or ledger record is published.
3. **Severity 2 - An interrupted case mutates caller state.** With the same injected error, `rvt_judge1.judge_batch` is expected to leave the caller's case dictionary and input files intact. The dictionary gains an `osha` key before readback. The original, output, and expectation file bytes remain identical.

Each finding has a strict expected-failure test.
