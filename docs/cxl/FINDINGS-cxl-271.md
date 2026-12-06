# cxl-271-rvt-judge1 error paths

## Coverage

There are no explicit `raise` statements in `tools/rvt_judge1.py`. All three
`except` clauses were reached. None were unreachable.

| Handler | Injected failure | Observed behavior |
| --- | --- | --- |
| `guest_run`, upload checksum | `PermissionError` from guest checksum command | Suppresses the error and starts the job. A known digest mismatch instead skips the job. |
| `guest_run`, guest cleanup | `PermissionError` from remote removal | Suppresses the error and returns the complete local dump. Remote inputs and dumps can remain after a failed cleanup. |
| `judge_batch`, ledger append | `PermissionError` opening the ledger | Logs the message, preserves the completed verdict and cache, and returns the verdict. |

`KeyboardInterrupt` propagates at all three sites. The two `guest_run` handlers
are silent broad `except Exception` clauses. The ledger handler also catches
`Exception`, with a diagnostic. There are no bare `except:` clauses.

The tests also exercise representative propagated errors in `sha`, `ids_for`,
`parse`, `verdict`, `twin_string`, `classify_extra`, and `load_case`.
Checks use seeded synthetic payloads, fabricated oracle records, and stubbed
guest calls. Only local effects of the guest failure paths were verified.
`judge_batch` adds the derived `osha` field to its input case dict. The tests
check that the existing fields and input file bytes are preserved.

## Defects reproduced by strict xfails

| Function and input | Expected behavior | Actual behavior | Severity |
| --- | --- | --- | --- |
| `guest_run`, damaged upload with an `OSError` from the checksum command | Withhold the result until a verified copy is available | Silently runs the job and returns a clean-looking dump from the damaged copy. Empty or non-digest responses can also bypass the check. | 1 |
| `guest_run`, download writes a prefix then raises `OSError` | Propagate the error and remove the incomplete dump | Propagates the error and leaves the truncated dump at the final path. | 1 |
| `judge_batch`, ledger append writes a record prefix then raises `OSError` | Preserve existing ledger bytes and report the append failure | Logs the failure and leaves invalid JSONL in the ledger. | 1 |
| `judge_batch`, verdict write writes a prefix then raises `OSError` | Propagate the error and leave no incomplete verdict | Propagates the error and leaves a truncated file at the final verdict path. | 1 |
| `judge_batch`, one undeclared deletion plus one hash difference proven volatile on the explanatory control open | Keep FAIL for the undeclared deletion | Changes FAIL to PASS after accounting only for the differing hash. | 1 |
