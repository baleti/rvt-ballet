# cxl-289 aliases boundary findings

## Severity 1: a failed initial write can leave an accepted, truncated command

- Function: `rvtballet.aliases.load()`.
- Input: a missing aliases file and a synthesized default with one four-letter
  command. The in-memory writer persists the line through the command, dropping
  the final one or two command characters and the newline, then raises an
  `OSError` representing a full disk.
- Expected: the initial call and the next call return the complete default
  command, or the incomplete file is cleanly refused.
- Actual: the first call returns the complete command from the fallback. The
  second call sees the file, accepts the truncated command, and silently returns
  it. Both truncated-command cases are strict expected failures. The control
  case, which loses only the newline, returns the full command on both calls.

## Boundary inventory

| Source expression | Coverage |
| --- | --- |
| `split(';', 1)[0]` | Zero, one, and two semicolons. The text before the first semicolon survives, and a comment-only line cannot introduce an alias. |
| Comma membership and `split(',', 1)` | Zero, one, and two commas. A missing separator skips the line, and a second comma remains in the command. |
| Truthiness of the stripped alias | Zero, one, and two characters. |
| `startswith('*')`, `len(c) > 1`, and `c[1:]` | Missing, single, and repeated leading stars. Trimmed command-field lengths of zero, one, and two. |
| `encoding='utf-8'` | The digit is part of the codec name. It does not specify a parser size or threshold. |

The loader takes no numeric arguments. Decimal text for -1, 0, 1, 2,
2**31-1, 2**31, 2**32-1, 2**32, and 2**63 round-trips as alias keys and
command arguments. Negative or multi-gigabyte lengths are outside the test
inputs. The module defines no file-size limit, page or sector size, division,
modulo, shift, or struct format. No struct.error, OverflowError, or
MemoryError escaped in the exercised cases.
