# Reading a .rvt that may be saved at the same time (torn reads)

Guarantee (rvtballet/stable.py, used by `rvt-ballet <query>`, info, counts, diff, check): a command never prints an answer derived from a file that
changed while it was read. Instead it prints one line and exits 75 (changed / still being saved, retry) or 1 (not a complete file).

What is checked, in order, for every .rvt/.rte/.rfa argument:
1. quiet period: modified less than 5 s ago (`--quiet-secs N`, env RVTBALLET_QUIET, 0 = off), stat still moving, or a fresh side file next to it
   (`<name>.NNNN.rvt`, `*.tmp`, `*.lock`...): wait with backoff (up to 6 retries), then refuse (exit 75).
2. entry fingerprint: size, mtime_ns, inode, device and a hash of 18 sampled blocks (head 64 KB, tail 64 KB, 16 spread 4 KB blocks); compound-file
   header/FAT check (truncated or zero length files refused).
3. exit fingerprint, compared with the entry one; any difference replaces the answer (also replaces a parse error caused by the tear).
4. fastquery additionally compares the open handle and the path after every query (existing check, now the same exception type).

`--snapshot`: copy to a private temp dir (needs free disk of the file size; a 1 GB copy from /mnt/c takes about 60-90 s, not measured here), accept
the copy only when the source fingerprint is equal before and after and the copy matches size and sampled blocks, query the copy, delete it.

Measured overhead, unchanged 22 MB HVAC sample: guard 2 ms (fingerprint 0.7 ms, header/FAT check 4.5 ms); both are independent of file size
except the FAT read (1 MB per GB). Measured on a 1 GB random file on local disk, page cache warm: fingerprint 0.6 to 1.2 ms per call (two per query), so well under 0.1 s; cold-cache and 9p cost not measured.

Not guaranteed: a writer that rewrites bytes BETWEEN the sampled blocks without changing size or mtime_ns and finishes inside one query is only
caught by `--snapshot` (which compares size and samples, not every byte either); a file system with coarse mtime (FAT, some 9p/SMB caches) weakens
check 1 and 3; Windows share modes are invisible from WSL; side files are only seen if the share lists them.

Observed Revit write pattern (MEASURED 2026-11-20, Revit 2024 in the offline VM, 22 MB HVAC sample, Save As over an existing file, local guest disk, poller every few ms; tools/rvt_save_timeline.ps1, row in rvt-save-pattern.tsv): NOT temp plus rename and NOT in place. Revit moves the existing file aside (the old name becomes `<name>.0001.rvt`, a full-size backup side file; the target name is GONE for about 0.1 s), then creates a NEW file (new file id) at the same path, which is visible immediately at about 200 KB and grows in steps (about 2.5 s for 21.5 MB, first steps 0.2, 0.8, 1.4, 2.2, 2.9 MB) until its final size; a second save repeats it with another new file id. The window therefore shows: missing file, then a small valid-looking but truncated file, then a growing one. The guard covers each stage (missing file exit 75, size or file id change, compound-file truncation check, side-file detector sees `<name>.0001.rvt`). Emulated by w_revit_recreate_grow in tests/test_stable_read.py. Not measured: Synchronize with Central, autosave, a 1 GB model, a Windows share seen from WSL (timing differs, order does not).
truncate then rewrite, temp file plus atomic rename, append, symlink swap.

Strict mode: RVTBALLET_FULL_HASH=1 makes the fingerprint hash the whole file (catches a rewrite between sampled blocks with the mtime restored; costs one full read of the file, so about the snapshot copy time).

Zero regions: a file that was extended (preallocated) and not yet filled, or has a hole from an interrupted copy, looks structurally valid to the FAT check. `cfb_check` also refuses a file whose last 64 KB are all zero or in which two or more of the 16 spread sampled blocks are all zero (none of 1080 sampled blocks in 60 real files were; RVTBALLET_ALLOW_ZERO_BLOCKS=1 accepts a genuine exception). Not caught: a zero hole smaller than the sampled blocks (for example the last 4 KB only); the gzip CRC of the segments that a query really reads still catches those it touches.

Checksum failures: when a gzip segment that a query reads fails its CRC32, the query is retried (2 x, 2 s apart, a save in progress can cause it); if it still fails the answer is printed with a WARNING on stderr and the exit code is 3 (not 0), so a script or agent does not take a possibly incomplete answer for a clean one. RVT_Q_NO_DAMAGE_RETRY=1 skips the retry.

Wait budget versus save length: the quiet-period wait retries 6 times with doubling backoff (1, 2, 4, 8, 16, 30 s), about 61 s in total, then exits 75 with the message. The measured Revit save writes about 9 MB/s in the VM (21.5 MB in 2.5 s), so a 1 GB model may stay in the growing state for roughly 2 minutes: a query started in that window is REFUSED (exit 75), never answered; a script or agent should wait and retry (or use RVTBALLET_QUIET / a longer retry loop) rather than treat 75 as a failure of the model. Second measurement (Revit 2024 VM, 51 MB Facades sample): the new file grows 1.4 MB to 52.7 MB in about 0.3 s (roughly 170 MB/s, much faster than the 9 MB/s above, which was dominated by the first step), so the 2 minute figure is a pessimistic upper bound; extrapolated, a 1 GB save writes in under about 10 s once the file appears. The same move-aside-recreate-grow pattern, with a 16 KB stub for about 9 s before the real write on Save As to a new name and the old name GONE for a few ms. Not yet measured on a real 1 GB save, a 9p share or Synchronize with Central.

Per-phase detail of the same measured run (one Revit session: SaveAs new, SaveAs overwrite, Save): (1) SaveAs to a new path left a 16 KB file at the target for about 26 s before the next phase (a stub; no growth was seen by the poller in that window, so a reader meeting it must refuse it: cfb_check does, a 16 KB file is a prefix); (2) SaveAs overwrite: the name is GONE, then a new file id grows 0.2 to 21.5 MB in 2.7 s; (3) Save: the poller got ACCESS DENIED on the file for one poll (a share-mode lock while Revit swaps files; from WSL this shows as PermissionError or EBUSY and the guard maps an unreadable file to exit 75), then a new file id grows 0.2 to 21.5 MB in 1.3 s. All three phases are covered by tests: prefix refusal (test_every_growing_prefix_of_a_real_sample_is_refused), unreadable file, missing file, and w_revit_recreate_grow.

Observed Revit write pattern for Synchronize with Central (MEASURED 2026-11-21, Revit 2024 VM, 22 MB HVAC made workshared, central plus a local copy, two synchronizations; row with suffix `ws` in rvt-save-pattern.tsv): the central file is NOT replaced. Its file id stays the same and it is rewritten in place: the size moves between 21.55 MB and 22.76 MB (a 1.2 MB swing) in bursts several seconds apart, and the central's `<name>_backup` folder is filled with `.rws`/`.dat` files (a side file the guard already detects). Classifier name: truncate-then-rewrite (in place, same inode). Covered by the size/mtime fingerprint and the `_backup` side-file rule; the in-place and truncate-then-rewrite writers of tests/test_stable_read.py emulate it. Autosave is not measured.

Autosave (NOT measured; reasoned, treat as unverified): Revit writes autosave copies to its own Autosave folder under the user profile, not over the model, so the model path should not change; if a build instead touches the model path, it is covered by the same fingerprint, side-file and container checks as Save. Triggering it needs the UI timer (minutes) in the offline VM and was not attempted.
