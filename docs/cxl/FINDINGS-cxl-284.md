# cxl-284-rvtfile-sequence

## Open descriptor after a header read error

- **Function** `rvtballet.rvtfile.file_info`
- **Input** An openable synthetic OLE container with no `BasicFileInfo`
  stream. The caller retains the resulting `OSError` for diagnostics.
- **Expected** The error propagates and the OLE reader releases its file
  descriptor before control returns to the caller.
- **Actual** The traceback retains the OLE reader through the `file_info`
  frame. That function never closes the reader, so repeated retained errors
  increase the open descriptor count. The Linux regression uses a real
  descriptor owned by a synthetic reader and checks `/proc/self/fd`.
- **Severity 2** Repeated failures can exhaust descriptors in a long-running
  process. The failure is visible to the caller.

The index sequence exercises the wrapper against an in-memory backend. The
source-only checkout does not include the persistent index implementation.
