# cxl-049 aliases findings

- `load()` with `FILE="aliases.pgp"` in an empty working directory should
  create the default configuration on first use, as the module docstring
  promises. It calls `os.makedirs("")`, catches the resulting
  `FileNotFoundError`, and returns the default mapping without creating the
  file. Severity 2 because the returned defaults are correct and no file is
  damaged. A passing test pins the current behavior and a strict xfail records
  the expected file creation.
- `load()` maps `W, *FIND North,  Wing` to
  `{"w": "find north,  wing"}`. This preserves the comma and spacing but
  also lowercases the argument text. If the receiving command treats arguments
  as case-sensitive, preserving `North,  Wing` would be necessary to pass the
  intended argument. That would be severity 1 for silently altered data.
  The command consumer's case requirements are unverified, so the test asserts
  the current behavior.
