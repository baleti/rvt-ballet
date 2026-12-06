# cxl-287 category boundary findings

| Severity | Function and synthetic input | Expected | Actual |
| --- | --- | --- | --- |
| 1 | `resolve`: a Family's surrogate points to a category chain ending in builtin `-200` after four or five parent links | Return `-200` for an acyclic chain with a builtin endpoint, as described by the resolver docstring | Returns `NOCAT` with no diagnostic. Four loop iterations reach the builtin but never check it. Three links resolve correctly. |
| 1 | `_sc` and `resolve`: with `W=4`, a GStyleElem body contains `2**32 + 1`, and category ID `1` has parent `-200` | Reject the malformed word with a validation error | Subtracts the modulus once, turning the malformed value into `1`. Resolution silently returns the unrelated builtin `-200`. In isolation, words at the modulus and one above it return `0` and `1` for both scan widths. |
| 2 | `resolve`: a GStyleElem body contains `-2**63 - 1` with a signed 64-bit scan output array | Reject the out-of-range body value with a validation error before assignment | Passes the value through signed conversion and leaks `OverflowError` when assigning it to the output array. The signed floor and the value immediately above it succeed. |

The first finding also has a four-link header case in
`tests/test_q11_categories.py`. The new cases reach the same limit through
the family-surrogate path. The two malformed word findings use synthetic
reduced records. Whether the upstream decoder can produce those words
from a project file was outside this sweep.

## Boundary inventory

- `NOCAT = -(1 << 62)`, the `-1` no-category marker, and the `v < -1`
  and `v > 0` comparisons are covered through header precedence. A parent
  entry for zero verifies that zero still cannot trigger a parent walk.
- Signed conversion uses eight bits per byte, a default width of eight
  bytes, a sign threshold at `2**(8*W - 1)`, and a modulus at `2**(8*W)`.
  The sweep covers neighbors of the four- and eight-byte widths, sign and
  modulus transitions, the signed floor, and refusal of zero and negative
  widths. Oversized widths that would drive huge shifts are outside the
  scan-width domain and were left unexecuted.
- The four-iteration parent budget is covered with zero through five
  links. Class lookup covers the `65535` missing-class marker, both
  adjacent indices, and the end of the synthetic class table. Negative
  indices exercise Python's sequence semantics outside the unsigned scan
  class-index representation.
- Empty and small scan arrays exercise the length-based loop. Large
  integers are exercised as scalar values and element IDs without large
  arrays, including `2**63` as an unsigned element ID. Subcategory names
  check conversion of numeric keys to Python integers.
- The remaining comparisons in the module are class names, field
  presence, or string predicates. The module has no page or sector size,
  file-size threshold, division, modulo, or struct format. The numbers
  in the module docstring enumerate sources or occur in an example name.
