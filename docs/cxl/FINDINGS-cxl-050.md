# cxl-050 aliases documentation audit

The module docstring and the PGP header are the two documentation sources.
There are no Python comments or function docstrings in this module. The
tests exercise the path selection, exact defaults on first load, PGP line
syntax and comment handling, edits between calls, and write behavior.

| Function or scope | Claim | Observed behavior |
| --- | --- | --- |
| Module initialization and `load()` | Aliases live at `~/.config/rvt-ballet/aliases.pgp`. | With the override unset or empty, the path comes from `plat.dirs.config_dir('rvt-ballet')` and ends in `aliases.pgp`. A nonempty `RVT_BALLET_ALIASES` replaces the path. The exact platform directory is unverified because the provider is absent from this checkout. |
| `load()` | The file is created with the defaults on first use. | First use creates the exact default text at an available path with a parent directory. With a missing bare filename override such as `aliases.pgp`, directory creation receives an empty path and fails. The caller gets defaults in memory, and no editable file is created. Strict xfail. Severity 2 (initialization fails without a diagnostic). |
| `load()` | The file is never overwritten. | An existing file is opened read-only. If a user file appears after the missing-file check and before the write, it is opened in truncating mode and replaced with defaults. Expected the user's text and its alias to survive. Strict xfail. Severity 1 (user data overwritten). |
| `load()` | `ALIAS, *COMMAND [arguments]` allows arguments. | A synthetic `OPEN` line with a mixed-case filename returns a command string with the filename lowercased. Expected the argument spelling to survive so a case-sensitive path can be used. Strict xfail. Severity 1 (wrong argument returned silently). Command execution is outside this audit. |
| `load()` and application callers | Command-line aliases, in "acad.pgp style". | The stated line syntax and semicolon handling are testable and work. The checkout has no caller for this loader or reference parser that would establish command-line integration or broader AutoCAD PGP compatibility. |
| `load()` and application callers | "edit freely; reload the page to apply". | Edits are read on the next call to `load()`. The page reload trigger is untestable here because no page integration for this loader is present. The parser also treats semicolons as comment delimiters inside quoted text, consistent with the unconditional delimiter in the docstring. |

## Existing direct tests

`load()` is the only function, and it already has direct tests in
`tests/test_q11_rvtfile_info.py`. No functions lack a direct test. The
existing stability test covers duplicate alias precedence and malformed
lines. Its tuple-contract neighbor expects tuple values, which the module
does not promise and does not return. The new audit exercises the documented
behavior and the additional cases above.
