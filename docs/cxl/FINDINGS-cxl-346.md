# cxl-346-rvt-judge1-sequence findings

## Severity 1: Explanation can pass an output with undeclared missing elements

- Function: `judge_batch`.
- Input: A clean control with two element hashes, an output that changes one
  hash and omits the other element, and an empty allowed set. Enable
  `RVT_JUDGE1_EXPLAIN=1` and have the explanation reopen show that the
  changed hash also varies in the unedited control.
- Expected: FAIL for the undeclared missing element even after the hash change
  is explained.
- Actual: The explanation branch upgrades the verdict to PASS when every
  inspected hash change is volatile. The missing element is outside the
  intersection used for explanation, so the damaged output is accepted and
  PASS is written to the verdict report and ledger.
- Regression: `test_explain_cannot_waive_missing_elements` (strict xfail).

## Severity 2: A batch leaves a process-wide environment change

- Function: `judge_batch`.
- Input: An in-process batch with `RVT_WARM` initially unset and a simulated
  control that returns no output.
- Expected: The batch returns an infrastructure verdict and the caller still
  has no `RVT_WARM` setting.
- Actual: The batch returns the infrastructure verdict but leaves
  `RVT_WARM=1` in the caller's environment, where subsequent code or child
  processes can observe it.
- Regression: `test_batch_preserves_unset_warm_environment` (strict xfail).
