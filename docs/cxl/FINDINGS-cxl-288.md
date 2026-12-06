# cxl-288 category sequence findings

## Severity 1

`resolve()` silently returns `NOCAT` for a Family with a missing header
category when its FamilySurrogate points to a chain of four or more
CategoryElem records ending in a valid built-in category. For example,
with header `-1`, a surrogate pointing to category 10, and the parent
chain `10 -> 11 -> 12 -> 13 -> -2000000`, the expected result is
`-2000000`. The actual result is `NOCAT` because the four-iteration
lookup follows the last link and exits before checking its target.
The strict xfail exercises this via the Family fallback while clearing
and rebuilding the same record table. The existing category tests
already cover the related positive-header chain case.

## Sequence coverage

Category lookup maps are local to each call. The module exposes no reset
API, so the tests reset the caller-owned record table with `clear()`.
Each passing sequence makes 48 calls across resolution, name extraction,
and class grouping. It checks repeated results, recovery after malformed
records, input preservation, and isolation from edits to returned values.
The tests found no change in module-level containers or in Linux file
descriptor counts.
