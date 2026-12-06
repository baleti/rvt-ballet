# Category type fuzz findings

The tests exercise `_sc`, `kind`, `resolve`, and `subcategory_names` with
seeded, in-memory inputs. None of the calls attempted filesystem writes. Each
call runs with a two-second SIGALRM timer and an audit guard against filesystem
mutation. The timer uses the POSIX signal API. NumPy-dependent cases use
`pytest.importorskip`.

The module has no documented exception types. The tests pin the exact exceptions
from direct argument operations such as `int()`, string membership, width
arithmetic, and the initial mapping or copy operation. Nested record and scan
failures have strict xfails that expect a clear validation error and record the
specific exception that currently escapes.

## Severity 1

| Function and synthetic input | Expected | Actual |
| --- | --- | --- |
| `_sc(huge, 8)` with a positive word above the 64-bit unsigned range | Reject the out-of-range word or produce an in-range signed value. | Subtracts one 64-bit window, leaving a positive result outside the signed range. |
| `kind(["Material"])` or `kind({"Material": 1})` | Reject the non-string class name or return the unclassified group. | Returns `"style"` because container membership matches the token. |
| `resolve` with class index `-1`, class names `["Synthetic", "CategoryElem"]`, and a matching category record with parent `-200` | Reject the invalid index or leave the unresolved category as `NOCAT`. | Python selects the last class name and the scan reports category `-200`. |
| `resolve` with one category but two class indices and two element IDs | Reject mismatched lengths or account for both rows. | Returns one category and silently omits the second row. |
| `resolve` with a boolean category array containing `True` and no matching records | Reject the dtype or return the integer `NOCAT` sentinel. | Assignment coerces the sentinel to `True`, so the output still contains `True`. |
| `subcategory_names` with IDs `14` and `14.75` and different names | Reject the fractional ID or preserve the original name at ID `14`. | Both IDs become `14` and the second name silently overwrites the first. |

## Severity 2

| Function and synthetic input | Expected | Actual |
| --- | --- | --- |
| `resolve` with one category and an empty class-index array, name table, or ID array | Report which scan input is inconsistent with a validation error. | A nested lookup leaks `IndexError` in all three cases. |
| `resolve` with a NaN class index and a list of names | Reject the invalid index with a validation error. | The name lookup leaks `TypeError`. |
| `resolve` with `fields=None` or no `fields` key in a category record | Reject the malformed record with a validation error. | Dotted access leaks `AttributeError` for null fields, and record lookup leaks `KeyError` for missing fields. |
| `subcategory_names` with a null category record, list-valued `fields`, or missing `fields` | Reject the malformed record with a validation error. | Leaks `TypeError`, `AttributeError`, and `KeyError`, respectively. |

The suite asserts the current filtering of empty and non-string names by
`subcategory_names`, which the docstring does not specify. It also records
that empty scans bypass class, ID, and width handling. The existing
`test_long_parent_chain_matches_docstring` already covers the separate
four-iteration parent lookup limit in `resolve`.
