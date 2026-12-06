# cxl-290 aliases findings

## Basename override skips first-use file creation

- Function `rvtballet.aliases.load()`.
- Input is a basename such as `aliases-1234.pgp` in `RVT_BALLET_ALIASES` when that file does not yet exist in a writable working directory.
- Expected behavior is to create an editable file containing the defaults and return those aliases. The function returns the default aliases but leaves the path absent. The empty parent from `os.path.dirname(FILE)` causes `os.makedirs('')` to raise, and the fallback masks the creation failure.
- Severity 2. First-use setup is silently skipped. The returned aliases are correct and no file is damaged.
- Regression coverage is a strict xfail in `test_relative_basename_override_creates_default`.

## File closure depends on finalization

- Function `rvtballet.aliases.load()`.
- Input is a missing alias file under a writable configuration directory. The first call opens the file for both writing and reading.
- Expected behavior is for both handles to be closed when the call returns. When the test retains the handles to prevent finalization, the function returns with both still open. CPython normally closes the handles immediately through reference counting. The Linux descriptor-count test confirms no net descriptor growth in that runtime.
- Severity 2. Delayed finalization can retain descriptors across calls.
- Regression coverage is a strict xfail in `test_load_closes_handles_before_return`.
