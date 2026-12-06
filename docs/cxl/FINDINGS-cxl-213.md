# cxl-213 infocli error paths

## Coverage

Every explicit raise and except branch in infocli.py is reachable with synthetic
inputs. No such branches remain uncovered.

- Public `main` re-raises both `SystemExit` and `KeyboardInterrupt`, catches
  `MemoryError`, and handles all three outcomes of its broad exception handler
  (file changed, trace enabled, and a one-line read diagnostic). The tests
  disable the stable guard so backend errors reach infocli's own handlers.
- Public `cache_file` has no explicit raises or handlers. Tests cover a
  missing input at stat and a permission failure during a source fingerprint.
- The private helpers also have coverage. `_check` handles an injected
  save-gate import failure, `_same` falls back after both conversion error
  types through `_ops`, and `_scan_cached` swallows an injected cache read
  failure and attempts a rescan.
- There is no bare except clause. The two bare raises in `main` preserve
  the original exception.

## Defects

- Severity 1 (partial cache written). When `_scan_cached` gets a
  `PermissionError` replacing its JSON after publishing the NPZ, it should
  leave no new cache files. It currently leaves the temporary JSON and a
  published NPZ without its metadata. With an older JSON already present,
  that publication order can also pair older metadata with newer arrays.
- Severity 1 (damaged cache accepted). When `_scan_cached` sees valid JSON
  whose companion NPZ is missing, it should rebuild the pair or surface a
  rescan failure. It returns cached metadata immediately. A caller that later
  requests arrays can fail separately.

Both defects have strict expected-failure tests. The publication test uses
NumPy and skips if it is unavailable.

## Swallowed exceptions

`_scan_cached` uses `except Exception: pass` on cache reads. A permission
problem or malformed JSON can disappear from diagnostics if the rescan
succeeds. If the rescan fails, the caller sees the rescan error without the
original cache error. `_same` catches numeric conversion errors and compares
string forms, so these errors are invisible in operation matching. That
fallback is exercised with quoted text and a null value.
