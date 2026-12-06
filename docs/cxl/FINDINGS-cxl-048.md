# cxl-048 aliases type and value robustness

`rvtballet.aliases.load()` is the only public function. The module has no
underscore helpers. The function takes no arguments, so tests vary its
configured `FILE` path and use seeded synthetic PGP contents. The source
handles `OSError` by parsing the built-in defaults and documents no
propagated exceptions. Calls have a two-second POSIX alarm, and filesystem
writes are confined to pytest's temporary directory.

| Function | Input | Expected | Actual | Severity |
| --- | --- | --- | --- | --- |
| `load()` | A valid UTF-8 alias named U+FFFD followed by an alias whose key is a lone UTF-8 continuation byte | Ignore the damaged line and retain the valid alias | Replacement decoding gives both lines the same key and silently replaces the valid command | 1 |
| `load()` | A line with a NUL byte as its alias key | Ignore the damaged line | Returns the NUL key and its command as an ordinary alias | 1 |
| `load()` | A missing bare relative path such as `aliases.pgp` | Create the default file in the current directory on first use | Directory creation for the empty parent fails and the loader returns defaults without creating the file | 2 |
| `load()` | `FILE` set to `None`, a list, a dict, a negative integer, or NaN | Reject the invalid path at the load boundary or use the defaults | A `TypeError` escapes from the path existence or directory-name check | 2 |
| `load()` | `FILE` set to `10**100` | Reject the invalid path at the load boundary or use the defaults | An `OverflowError` escapes from the path existence check's file descriptor conversion | 2 |
| `load()` | A configured path containing an embedded NUL | Reject the invalid path at the load boundary or use the defaults | `open()` raises an uncaught `ValueError` | 2 |

Only the string path cases can be supplied directly through the environment.
The type cases exercise the module's configuration global directly. An empty
path, a directory, and an overlong path return defaults without writing a
file. The documented line format does not specify malformed encoding or
control character handling. The two severity 1 tests require damaged records
to be ignored so that they cannot enter or change the alias map.

Verification on Linux yielded 8 passed and 11 strict xfailed.
