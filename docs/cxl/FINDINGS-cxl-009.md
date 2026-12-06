# cxl-009 RVT file information findings

| Function | Synthetic input | Expected | Actual | Severity |
| --- | --- | --- | --- | --- |
| `rvtfile.saves` | A UTF-16LE username beginning with U+00E9 and followed by 12 ASCII letters, then the save-record fields and a plausible timestamp | The full username paired with the timestamp | The ASCII suffix paired with the correct timestamp. This can silently misattribute `file_info`'s last save. | 1 |
| `rvtfile.editors` | The same increment-table record | The full username in the editor list | The ASCII suffix in the editor list. Editors whose names share that suffix can be conflated. | 1 |

Both failures have strict expected-failure tests. The test decoder supplies
synthetic inflated bytes, and the CLI tests substitute the container and
filesystem metadata. The suite exercises parsing and formatting through those
interfaces.
