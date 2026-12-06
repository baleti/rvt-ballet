# cxl-282 stable sequence findings

## Severity 1: cfb_check accepts a FAT link beyond EOF

The synthetic v3 compound file has two sectors. Its directory starts in
sector 1. The FAT entry for sector 1 points to sector 7, beyond the end of
the file. Expected `cfb_check(path)` to raise `Damaged`. It returns
`None` and accepts the damaged file. The bounds check examines the
positions of used FAT entries while the directory check only checks
whether its entry is marked free. The out-of-range link value passes
both checks.

Strict xfail in `test_cfb_rejects_out_of_range_fat_link`.

## Severity 1: run bypasses validation in an independent concurrent call

One thread holds open a guarded `run()` callback on a valid synthetic
compound file. A second call on the main thread passes an existing
`.rvt` file with an invalid signature. Expected the second call to
reject the damaged file with status 1 before invoking its callback.
It invokes the callback and returns its status 19. The process-wide
`_ACTIVE` flag treats the independent call as reentrant.

Strict xfail in `test_run_checks_independent_call_while_another_is_active`.
