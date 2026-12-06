# CLI integration findings

The tests run 100 seeded synthetic CFB files through `cli.main`, `infocli`,
the `stable` guard, and `rvtfile`. The JSON checker uses the generated
metadata and source file attributes as its expected result. An injected
project metadata read failure after BasicFileInfo parsing exits 1 with a
single diagnostic and leaves stdout empty and the source bytes unchanged.

## Severity 1 - damaged metadata reported as empty

- Function: `rvtballet.rvtfile.project_information`, reached through
  `cli.main(["info", FILE, "--json"])`.
- Input: Seed 16101, a valid CFB directory and FAT with intact BasicFileInfo
  and a ProjectInformation stream whose ZIP bytes have been replaced.
- Expected: A nonzero exit with no metadata report because a present
  ProjectInformation stream is unreadable.
- Actual: Exit 0 with `"project": {}`. The ZIP error is swallowed, so the
  output makes damaged metadata indistinguishable from absent metadata.

## Severity 1 - failed conversion leaves partial model output

- Function: The `convert` branch of `rvtballet.cli.main`.
- Input: Seed 16102 and a fresh explicit output path. The injected
  `build.convert` writes a synthetic `mesh.bin` and then raises.
- Expected: Exit 1 and removal of any partial model artifacts. An error
  diagnostic may remain.
- Actual: Exit 1 with a diagnostic, while the partial `mesh.bin` remains
  next to `progress.json`. The source bytes are unchanged.

Both findings have strict expected-failure tests. The geometry builder and
server are absent from this checkout, so the conversion test exercises the
real CLI error path with a stand-in builder. The info tests use the installed
`olefile` parser and skip if it is unavailable. Their synthetic containers
contain no increment table and require no external decompressor.
