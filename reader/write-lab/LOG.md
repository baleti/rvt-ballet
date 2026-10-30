# write-lab LOG (started 2026-10-11)  -  experiments in WRITING .rvt files, validated in real Revit (offline VM, throwaway overlay, CID 30)
Rules: corpus samples only, copies only, nothing in git ($HOME is public: ~/rvt-research is git-excluded), VM offline.
VM: ci.sh --hold overlay on baseline (run id 20261011-113641, CID 30, 8G balloon, years 2020/2024/2026). Helpers: vmw.sh (put/get/up/job), jobs/dump.cs (open [audit] -> dump all elements+params -> optional SaveAs), cmp_dump.py.

## M1 (11:40) container round trip - PASS (2020)
cfb.py = own CFB reader/writer (4096-byte sectors, keeps directory tree/ids/clsid, re-lays out sectors). Re-serialised 18_rst_basic_sample_project.rvt with no stream edits:
file is not byte-identical (different sector order) but all 13 streams are byte-identical; same size (5,906,432).
Revit 2020: opens with no dialog/recovery; 12,499 elements; identical to original except `File Path` param (path differs) and a few lazily-evaluated params that also differ
between two opens of the ORIGINAL (Copy/Monitor Options, PropertySetElement params - Revit nondeterminism, ignored by cmp_dump.py).
Open with Audit=true: also fine, no failure messages; SaveAs of the round-tripped file works (5,906,432 bytes).

## M2 (11:55) page trailers ARE verified by Revit
Zeroing the 353-byte trailer of every 65,249-byte page (86 pages) -> Revit 2020 died (process gone, no output) when opening. So trailers must be right.

## M3 (12:05) page trailer fully reverse engineered: interleaved CRC (a Hamming-like ECC)
Page of N bytes, B=8N bits, bits read LSB-first per byte in stream order. u interleaved codewords: bit j -> codeword j mod u, row j div u. Each codeword has L=B//u rows
(B mod u pad bits at the end, always <8, zero); first L-d rows data, last d rows = parity = (D(y)*y^d) mod h(y), h primitive trinomial of degree d, MSB-first, zero init.
 h: d=4 x^4+x+1, 5 x^5+x^2+1, 6 x^6+x+1, 7 x^7+x+1, 9 x^9+x^4+1, 11 x^11+x^2+1 (no 8, no 10 seen).
(u,d) depends only on N: minimise d*u over u>=65 with B mod u<=7 and 2^d-1>=L, d from the allowed set. Full page N=65249: u=255,d=11,L=2047 -> 255*11=2805 parity bits;
that is why 64,896 payload bytes + 353 trailer bytes (12 spare data bits (zero in full pages) + 2805 parity bits + 7 pad bits).
The LAST page of a stream is shorter (N bytes, any size) and carries the same kind of parity, so streams < 65249 also have it (the "unused bytes after gzip CRC" are zero fill + parity).
In last pages the spare data bits (<8) are not always zero (arbitrary); they are just data covered by parity.
Found by GF(2) polynomial gcd of two pages (g = x^2805+x^510+1), then generalised. ecc.py: params(N), parity(data,N), check(page).

## M3b (12:20) ECC verified on the whole corpus
ecc.py reproduces every page trailer of every stream of all corpus .rvt files 2017-2026 (23,522 pages; the 4 "bad" are an OLE `\x05DocumentSummaryInformation` stream, not a Revit page stream).
rvtw.Stream(data).build(keep_spare=True) rebuilds all 8 paged streams of a 2020 file byte-for-byte.

## M4 (12:30) same-size string edits in place: PASS on 2020, 2024, 2026
Tool: edit1.py (replace UTF-16 text, same char count, inside the gzip member(s) of Partitions/*; the member is re-deflated by zlib and padded with empty stored deflate blocks to the
EXACT original compressed length so no framing / offsets / page boundaries change; gzip CRC32 recomputed; page ECC recomputed for the touched pages).
 2020  18_rst_basic_sample_project.rvt  Level "FOUNDATION-2700" -> "FOUNDATION-EDIT" (2 occurrences in 1 member). Bytes differing in the file: 13,012 of 5,375,238 (one member + the ECC of ~1 page).
       Revit 2020: opens, Audit=true open OK, no failure messages, SaveAs OK. API dump: 12,499 elements; only the level name (and the names of views / sketch planes that display the level name) changed;
       with the substitution undone the dump is identical to the original (only Copy/Monitor Options lazy-param noise).
 2024  71_Construction-DefaultMetric.rte  Level "T.O. Slab" -> "T.O. EDIT": 3,925 elements, 0 unexpected differences, audit open OK, SaveAs OK. (11,105 bytes of 4.6 MB differ)
 2026  77_Construction-DefaultMetric.rte  same edit: 4,036 elements, 0 unexpected differences, audit open OK, SaveAs OK.
No audit/recovery dialog was raised by runjob.py (it answers dialogs and reports them: none).

## M5 (12:55) value edits (double / bool / ElementId) in 2020 via decoder offsets: PASS, and a cross-field consistency rule found
Tools: wlrec.py (decode one element record with field offsets, uses ~/rvt-research decoder read-only), wlpatch.py (same-size byte patches at offsets of the joined partition buffer, members re-deflated to the same compressed size).
 - Level 1351691 elevation (both Plane.m_origin z copies) -8.8583 -> -9.8425 ft and Level.m_isBuildingStory 0->1: Revit 2020 opens with Audit, SaveAs ok, API shows Elevation=-9.84251968503937 and Building Story=1; no other element differs.
 - FamilyInstance 1046264 (column): FamilyElemRef.m_elemId (Base Level) 245423 -> 1351691 alone: opens fine (Base Level changed, Length regenerated 10.17 -> 28.87);
   FamilyLevelRef.m_offset -0.328 -> -0.5 alone: opens fine (Base Offset, Length 10.34).
   BOTH together: Revit 2020 REFUSES the file: non-audit open = CorruptModelException "Some data in the file ... needs to be recovered. In the Open dialog, select the Audit option" (CArchiveException 105);
   Audit=true open = InternalException (crash class), and a failed open poisons the Revit session (every following open fails until Revit is restarted - always restart after a failure).
   Differential save (Revit API sets Base Level+Base Offset, SaveAs, decode both with the reader): Revit ALSO rewrites Element.m_assocLevelId (a redundant copy of the base level). Patching all three fields
   (assocLevelId, FamilyElemRef.m_elemId, m_offset) -> opens with Audit, SaveAs OK. So the file contains redundant copies that Revit validates when more than one thing is inconsistent.
   (Different deflate padding arrangements of the same member fail identically => not a container/deflate problem.)
 Lesson: edit all redundant copies (use the Revit API differential save to learn which).

## PROVENANCE / vendor SDK directive (user, 2026-10-11)
Rule: nothing vendor SDK-derived may be used (no vendor SDK SDK/headers/binaries/outputs, no schema/category.json, parameter.json). Ground truth only from the Revit VMs/API or the .rvt files themselves.
What write-lab used: own code (cfb.py, ecc.py, rvtw.py, wlrec.py, wlpatch.py, wlpart.py, wledit.py; ECC/page/frame structure reverse-engineered from the sample files and Revit behaviour here);
read-only imports of session 176's decoder modules rvt_scan, rvt_decode, rvt_es, rvt_inventory, rvt2text (schema comes from each file's own Formats/Latest stream). grep: none of these reference category.json / parameter.json / category_names / param_names.
Not verified by me: rvt_decode loads rvt_hints.json (decoder hints written by session 176); its origin is not documented here - if session 176 finds it vendor SDK-derived, the wlrec trace offsets (used in M5) depend on it. I did NOT read schema/category.json or parameter.json, and used no vendor SDK tool. All Revit-side truth in this lab comes from the VM (API dumps, open/audit results).

## M6 (13:10) size-changing string edits (rename Level + its view to a LONGER name) in 2020: PASS - container + record format facts learned
Facts (all verified against Revit as oracle):
 - Partition stream payload = 44-byte header + [gzip member][32-byte frame]... ; frame = u16 0x0d69, u32 own member size+8 (comp length incl 10-byte gzip header and 8-byte trailer, +8), u32 const, u16 0,
   u32 X1 (= number of records that START in the NEXT member), u32 next member size+8, u32 X2 (= next member raw length - 16*X1), u32 0x65, u32 0. The 44-byte header has the same fields for member 0 (X1 @24, size+8 @28, X2 @32).
   After the first run of 175 members come ~60 small "sections" separated by 220-byte gaps (frame + 188 bytes of section header incl. text 'Data generated by Autodesk Revit'); I only edit inside the first section (plain 32-byte frames).
 - Re-deflating a member to a different compressed size + updating the frames + re-paging the stream (ECC of every later page changes, last page size changes) is accepted by Revit (control test e3_recomp: no content change, 2 members recompressed smaller: opens).
 - RECORD HEADER: [u32 A][id (4/8 bytes)][u32 stamp-lo][u32 L][u16 class tag]: L = this record's total length - 16 and A of the NEXT record = the same value (backward link) (600/600 records verified; for 4-byte-stamp "short" records there is no L).
   Growing a record without fixing L (and next A) => CorruptModelException/CArchiveException 105 "needs to be recovered" even with correct frames. With L, next-A, frame fields and X2 all fixed: opens with Audit, SaveAs ok.
   stamp-lo changes when Revit edits an element (and ElemTable row fields 3/4 = increment counters 1007->1013); not needed to be updated for my edits.
 - Level 1351691 + its ViewPlan 1351711 renamed to 'FOUNDATION-2700-EXTENDED-NAME' (+28 bytes each): Revit 2020 opens (audit), SaveAs ok; dump identical to original except the two names.
 - Differential save (API Level.Name=...; SaveAs) showed Revit does exactly: both strings changed, record length +28 (730->758), A of next = len-16, new stamp, ElemTable rows updated for edited elements.
 - 2024 / 2026: same recipe, header is 20 bytes (8-byte id): L = record length - (4+W+8); frame tag 0x0e75 (2024) instead of 0x0d69, X2 = next raw - 20*X1.
   Level 5877 'T.O. Slab' -> 'T.O. Slab - renamed to a much longer level name' (+76 bytes) in 71_Construction-DefaultMetric.rte (2024: 3,925 elements) and 77_... (2026: 4,036): both open with Audit, SaveAs OK, dump identical apart from the level name (5 element names show it).

## M7 (13:35) structural edits in 2020, all PASS (open with Audit, SaveAs ok, dump identical but for the intended change)
 - e4: FamilySymbol 1040365 type name '200UB25.4' -> '200UB25.4-RENAMED-TYPE' (SymbolInfo.m_name, +26 bytes; all instances show the new Type Name, 19 dump rows) and Room 857191 name
   (ParamValueAString, +30 bytes) 'Master Bedroom' -> 'Master Bedroom Renamed Longer' (different members).
 - e5: add a parameter value to an existing element: Room 857191 got Comments (ParamValueAString paramId -1010106, from the Revit API BuiltInParameter value) = 'Added by write-lab':
   vector count 2->3 and 12+30 byte entry inserted at the front (set is ascending by paramId); record length fixes as in M6. Revit shows Comments=Added by write-lab, nothing else changed.
   Method: Editor.modify(eid, [(offset, oldlen, newbytes)...]) = same record-length/frame/ECC bookkeeping for arbitrary byte edits inside one record.
 - e6: DELETE element: TextNote 1386050 (473-byte record) removed from its partition member (record bytes removed, the next record's A := deleted record's A, frame X1-1, X2 recomputed as raw-16*X1,
   Global/ElemTable row removed and its row count (u32 @2) decremented, stream re-deflated/re-paged). Revit 2020: opens with Audit, 12,498 elements (one fewer), only that element missing, SaveAs OK.
   (The owning view's reference to the note was not touched and Revit did not complain.)
 - e6b control: same deletion WITHOUT removing the Global/ElemTable row -> CorruptModelException (needs recovery). ElemTable and partitions must agree.
 - e6 on 2024/2026: delete FillPatternElement 281158 (381-byte record; ElemTable has 40-byte rows, count @2): opens with Audit, 3,924 / 4,035 elements (one fewer), SaveAs ok.

## M8 (14:00) ADD a new element: BREAKS (what was learned)
Goal: insert a new simple element (clone of Level 5877 / FillPatternElement 281158 with a new id and unique name) into 71_Construction-DefaultMetric.rte (2024).
Differential save (API Level.Create + SaveAs, files/ds3.rte) shows what Revit writes for ONE new Level:
 - new record (id 301553 = the ElemTable tail counter, counter then +1) - Revit rewrites the whole file into a NEW partition stream (Partitions/59 -> 60) and groups records in its own order;
 - Global/ElemTable: +1 row (40 bytes: id, then u32 episode-index/increment fields all = new increment 0x203, id again at +20), row count (u32 @2) and the partition header copy (u32 @14) +1, 'next id' counter in the last 24 bytes of the stream;
 - Global/History: +17 bytes (new episode GUID, counters 03->04), Global/DocumentIncrementTable: +218 bytes (new increment record: user, times, counters);
 - Global/Latest (ADocument, 998 KB): +148 bytes: the new id is inserted into several per-category registries (lists of ids with a u32 count in front, e.g. for FillPatternElements: u32 54 + 54 ascending u64 ids,
   for Levels in 5 places) and several counters change; plus a build string header update.
 - record header stamp-lo = Adler32 of the record body (header incl. u32 stamp-lo and own length L excluded: body = bytes after the 8-byte stamp; verified on all samples; I recompute it in all edits now).
My attempts (all opened with Audit=true): plain clone + ElemTable row (+ header count) -> CorruptModelException 105; with unique name and Adler stamp -> same; grafting Revit's own new Level record+row+History+DocIncrement+Latest
 from ds3 into the original -> same 105; registering the new FillPattern id in the Global/Latest registry (count+1, id appended) -> Revit 2024 then HANGS/crashes on open (no exception), i.e. a different, later failure.
Likely reasons (not proven): the document-level registries / counters in Global/Latest must agree with ElemTable and partitions; Global/Latest is a big ADocument record whose internal layout I do not decode (session 176: not fully aligned),
and a new increment needs History + DocumentIncrementTable + Latest changes made together. Deleting works because stale ids in registries are tolerated, adding does not.
No standalone minimal NEW .rvt from scratch was attempted beyond this (it would need the same registries plus BasicFileInfo/ProjectInformation/Preview streams).

## SUMMARY (2026-10-11 14:15)
| experiment | 2020 | 2024 | 2026 |
|---|---|---|---|
| CFB container round trip (streams byte-identical) | PASS | - | - |
| zeroed/wrong page trailers | Revit dies | - | - |
| same-size string edit (level name) | PASS | PASS | PASS |
| double + bool edit (level elevation, building story) | PASS | PASS | PASS |
| ElementId + double edits on FamilyInstance (3 redundant fields) | PASS (needs all copies) | - | - |
| size-changing string edit (level / view / type / room names) | PASS | PASS | PASS |
| add parameter value (Room Comments) | PASS | - | - |
| delete element (TextNote / FillPatternElement) | PASS | PASS | PASS |
| add new element | FAIL (see M8) | FAIL | - |
Everything above opened with Audit=true and SaveAs worked; API dumps equal except for the intended change. Code: cfb.py ecc.py rvtw.py wlpart.py wledit.py wlrec.py wlpatch.py; drivers e*.py; harness vmw.sh rt.sh jobs/dump.cs cmp_dump.py.
Stamp-lo (Adler32) is recomputed by Editor.modify/clone but Revit also opened files where it was stale (same-size edits M4/M5), so it is not validated at open.

## M9 (14:50) ADD ELEMENT - SOLVED by replaying Revit's own addition; then de-oracling
Clean oracle pair: ds0 = orig2024.rte opened+SaveAs by Revit (no content change), ds4 = ds0 + FillPatternElement.Create (+ ds3b = ds0 + Level.Create). Diffing every stream ds0 vs ds4:
 - partition: THREE new records, not one: (1) ElementHeader record at the very START of the partition ([A][id8][L][tag 0x59f][body], 135 bytes incl. the next header's A; the first header in a partition has no A),
   (2) the element record itself (placed first among the element records), (3) a 22-byte record of tag 0xe80 (id + stamp 0x0110008f, L=2) in a later zone. All chains [A=prev L][...][L=len-hs] updated.
   X1 counts A-fields: header-region members (hs=16, X2=raw-16*X1; region = first members, ~16 header bytes/record) vs record region (hs=20). Members are limited to 131071 raw bytes: inserting 135 bytes at the start of
   member 0 overflows, Revit re-chunks the header region (cuts always right AFTER a record's A field), so X1 of members 0..6 changes (709/719 etc.).
 - the 220-byte section gaps: bytes 28..95 (a 68-byte blob) are different in every save even when the sections are byte-identical => per-save value; copied from the donor.
 - Global/ElemTable: +40-byte row (increment fields = new increment 0x204), count@2 +1, partition-header copy @14 +1, 'next id' counter u32 at len-12 +1.
 - Global/History: u16@14 +1, u32@814 +1, 17 bytes (new random GUID + 0x28) inserted at 818; Global/DocumentIncrementTable: +218 bytes (new increment record, counters+1);
   BasicFileInfo/Contents/ProjectInformation carry the new episode GUID/time.
 - Global/Latest: only the FillPattern registry changes (u32 count 54->55 at 27935 and the u64 id appended after 281158 at 28371); a Level add changes ~6 level registries.
Result: ds0 + oracle pieces replayed with my writer (e9.py) opens with Audit, 3,926 elements, SaveAs OK (t15_2024.rte).
Why all earlier attempts (M8) failed, found by bisecting from the valid ds4 side: my encoder of Global/Latest. Re-deflating Global/Latest at level 9 gives a 63.6 KB payload = a single page of an N that
Revit does not use; the file was rejected (CorruptModelException 105) even for an UNCHANGED Latest. Padding the member (empty stored blocks) back to the original compressed length (or any 2-page size) fixes it.
Likely cause: page sizes N for which no (u<=255, d) page layout exists (ECC rule); ecc.params now requires u<=255. Moral: keep original compressed lengths of Global streams (EXACT padding) unless longer.

## M10 (15:10) ADD ELEMENT self-generated (no donor bytes): PASS 2024 (e10.py)
Base ds0 (Revit-saved orig2024.rte), clone of FillPatternElement 281158 -> new id 301553 (= ElemTable counter+1), name 'WL pattern'. Pieces generated by my code:
 header record (copy of S's with both id occurrences replaced) at partition start (+A for the next header), element record (clone: ids, name, Adler stamp, L) as FIRST element record (after the A ending the header chain),
 22-byte tag-0xe80 record as the first of the item zone, X1/X2/hs per member with header-region re-chunking (cuts after the A field), partition header count +1,
 ElemTable row (episode 513, increments 515 = EXISTING ones - no new increment, History/DocumentIncrementTable/BasicFileInfo untouched), count+1, counter := new id, Latest registry (count 54->55, id appended),
 Global streams padded back to their original compressed length (EXACT).
 Revit 2024: opens with Audit=true, 3,926 elements, SaveAs OK; API dump = ds0 + exactly one element ('WL pattern', FillPatternElement, UniqueId derived from episode GUID + id).
 So a new increment/episode (History +17, DocumentIncrementTable +218, Basic/Contents/ProjectInfo GUIDs) is NOT needed to add an element.

## M11 (15:40) NEW TASK stage 2: generated Model Lines (Koch snowflake) - PASS in Revit 2024
Resync after remote-host OOM (my python had loaded a 27 MB Snowdon sample through the full decoder; from now every python job runs under `systemd-run --user --scope -p MemoryMax=4G -p MemorySwapMax=0`, experiments use the 5 MB .rte samples only).
Oracle study (ds0 = Revit-saved orig2024.rte; k_grid/k_line/k_wall = ds0 + one Grid / one SketchPlane+ModelLine / one Wall, see jobs/dsK.cs, adddiff.py):
 - Grid: NOT simple (also rewrites ~300 bytes of existing view records, 4 Latest ops) - skipped.
 - Model line (+ its new sketch plane): Global/Latest UNCHANGED (no registry), ElemTable rows only, partition = 3 insertions per element: ElementHeader at partition start, element record first in the record region, and a "zone record"
   (SerializedDummy for the sketch plane, a 248-byte GElement record for the line, which repeats the curve end points/direction/length as doubles and the element id).
 - Wall: 2 small Latest registry inserts, 2845-byte record - todo.
Writer additions: wlpart.cascade() (any region: members must start right after an A field; overflow beyond 131071 raw bytes is pushed into the next member, X1 recomputed from the record chain; reproduces the FillPattern file byte-identically),
 rvtgen.py (Gen: template from an existing element, chains of N headers/records/zone records, ElemTable rows+counter, partition header count), gen_lines.py (CLI: --shape koch|sierpinski|spiral|star --depth/--n --size --ox --oy).
Result: generated/koch2_2024.rte = seed files/k_line.rte (Revit-saved .rte holding 1 sketch plane + 1 line = templates) + 48 generated segments. Revit 2024 with Audit=true: opens, 49 ModelLine + 19 SketchPlane,
 every generated segment's end points equal the generator's (0 mismatches, 47/47 joints chained), SaveAs OK. (vj.sh + jobs/verify_lines.cs + chk_lines.py)
 - Insertion by splitting members (Partition.insert_at: data chain becomes NEW members, cut after A fields) replaces the cascade for big inserts; new members get a copy of the neighbouring frame.
 - Found why bigger counts failed (n>=70 lines: InternalException/105): global streams were re-deflated naturally (new compressed length -> last-page size N Revit never writes, ECC layout unknown for it).
   Rule now (wledit.save): a stream whose payload outgrows its original capacity is zero-padded to a multiple of 64,896 bytes so that every page is a FULL page (N=65249, the only size known valid); streams that
   shrink are padded back to the original compressed length. After that: generated/koch4_2024.rte (768 Koch segments) opens with Audit, 769 ModelLine, 0 coordinate mismatches, 767/767 joints chained, SaveAs OK.

## M12 (16:10) stage 1: generated Levels - PASS 2024
Oracle: Level.Create x1/x2/x3 on ds0 (files/ds3b, lv2, lv3). Latest delta per level is exactly 8 ops (positions in ds0 coordinates): count bytes 06->6+N at 85623, 87121, 88812; ids appended (8 B each) at 85675 and 87317;
 N x (id + u32 0) inserted before "01000000 06->6+N" at 87261; N x 28-byte entries (id, u32 1, 9.0, 9.0) before the count byte at 88984; at 89156 the two zero u32 become [N entries][u32 N][N entries][u32 N][N entries]; plus a cosmetic default-name counter text at 27679.
 gen_levels.py reproduces Revit's own lv3.rte Latest byte-for-byte (except the cosmetic text) and its ElemTable byte-for-byte. Per level: 167-byte header + 782-byte record (template = Revit's own new Level in ds3b: name + both plane origins z patched) + 22-byte dummy.
 Lesson: ElemTable rows must reference an EXISTING increment/episode triple of the seed (best existing row); using Revit's new increment number (516) without adding History/DocumentIncrementTable entries makes Revit silently DROP the elements.
 generated/lv3gen_2024.rte: Revit 2024 Audit open, Level count 6 -> 9 (L01 60, L02 70, L03 80 ft), SaveAs OK.

## M13 (16:35) tower generator (levels + sketch planes + closed polygons) - PASS 2024
genlib.py (make_level / make_sketchplane / make_line: patch ids, name, z, plane refs, datum plane id, parents lists, bbox, GElement coordinate triples) + gen_tower.py (CLI: --levels --spacing golden|linear|sine|setback --sides
 --r-law waist|taper|bulge|const --twist --jitter --seed). Templates: Level from Revit's ds3b, SketchPlane+ModelLine from k_line, seed = ds0.rte. ElemTable rows use the seed's best existing increment triple.
 generated/tower_small_2024.rte: 6 levels, 6 sketch planes (one per level, datum plane = that level), 30 lines; Revit 2024 Audit open: Level 6->12, ModelLine 30, SketchPlane +6, every end point and z matches, 6/6 polygons closed, SaveAs OK.

## M14 (17:00) tower in Revit 2024 and 2026
2024: tower30_waist (30 levels golden spacing + 30 sketch planes + 240 lines), tower20_taper_hex (20 levels, 120 lines), tower24_bulge_pent (24 levels sine spacing + jitter, 120 lines): all open with Audit, SaveAs OK, 0 mismatches, all polygons closed.
2026: same code, only the seed/template files (ds0 re-saved by Revit 2026 + Level.Create / SketchPlane+line saved by Revit 2026: o26_*.rte) and the 8 Latest offsets differ (the same 8-op level pattern appears at other offsets; 2026 Latest also
 shrinks ~12 KB after ANY transaction save, so the seed must itself be a transaction-saved file: o26_line.rte). tower_small_2026 + tower30_waist_2026 verified (levels, lines, closure, SaveAs).

## M15 (16:40) verification protocol rebuilt; three REAL defects found in generated files (all lines were only "audit-clean" by luck)
Triggered by user feedback (koch3 'Revit File Corrupted' without Audit, koch4 crashed Revit; towers worked). New tools: vcheck.py (offline invariants), campaign/{guest,stages,verify2.cs,builder,make,campaign}.py.
Defects found with vcheck + a fresh-process API open + bbox probe:
 1. STALE ADLER32 STAMPS: the line "zone record" (GElement) is patched (coordinates) but kept the template's stamp-lo. vcheck: "N records with a wrong Adler32 stamp" (48 for koch2, 768 for koch4, 240 for tower30...).
    Revit with Audit repairs/ignores it; without Audit large counts give the 'Revit File Corrupted' dialog / crash (koch3/koch4 on the user's VM). Fixed: genlib.restamp() for every patched record; all generators + Editor.modify recompute stamps.
 2. TEMPLATE-ONLY DIRECTION: the zone record holds the line's outline min/max (two copies, x,y,z each) next to the origin/direction/length; I had patched by value patterns (p0/p1), so lines with negative dx or dy had min>max
    => Element.get_BoundingBox == null for 32 of 49 koch lines (invisible/unselectable). Found by creating 7 Revit lines in different directions (files/kdir.rte) and diffing the zone records.
    Fixed: patch by offsets (48/96: min xyz, 72/120: max xyz, 188 length, 196 origin, 220 direction). verify2.cs now fails a file with any null bounding box.
 3. vcheck itself had two bugs (first header skipped; ElemTable row width detection) - fixed; it now runs on the seed first (0 errors) and compares seed records / new ids against the manifest.
Notes: lines sharing end points are NOT joined (Revit's own multi-line save adds EndInfo joins to neighbour ids; harmless). The 2024 template has no 3D view and plan views only for Level 1 (Site), Level 2, T.O. Fnd. Wall, T.O. Slab, T.O. Footing:
 generated Levels have no plan views; the template line sits on B.O. Footing (no plan view) so it is not visible in any plan - generators now put lines on a new sketch plane at Level 1/Level 2.
Protocol per file (campaign/stages.py): fresh Revit process each time: API open audit=false (dump, bbox probe, view probe, SaveAs, close, reopen saved, dump, compare), API open audit=true (same), UI path (Revit started with the file on its command line, dialog/state polled via /v1/info, documents listed).

## STATE AT USAGE LIMIT (2026-10-11 ~16:15)
Done: page-ECC cracked; edits/length-changing edits/delete validated 2020/2024/2026 (audit mode; non-audit retest pending for old e1-e6 files, they use stale Adler stamps in same-size edit tools wlpatch/edit1);
 add-element works for 2024+2026 (FillPattern, Levels, SketchPlane+ModelLines, towers, WALLS via fitted formulas - w1 scenario opens with audit=false, 0 volume/bbox errors, save+reopen equal); 2020 add-element still fails (graft of Revit's own pieces gives ModificationForbidden / 105; unresolved).
Defects fixed after user feedback: stale Adler stamps on zone records, line outline min/max by offsets (bbox null), vcheck bugs. Old files in generated/ (koch*, tower*, levels30, star*, sier4, spiral150 WITHOUT the 'c/d' suffix) are STALE: regenerate with current code.
Running: systemd --user unit rvtcampaign (campaign/campaign.py; results.tsv, SUMMARY.md, pass/, reg/); stop with `touch campaign/STOP`. It uses overlay VM CID 30 (run 20261011-134646). Dev VM CID 31 (20261011-155546) was stopped by me.
Todo: add walls to gen_spec in campaign.py (op exists in make.py), 2026 wall registry offsets (needs oracle), floors/roofs/columns, 2020, generated/clean/ deliverables, verify_all matrix, 2020/2026 project seeds.

## M16 (19:30) after the second usage reset
- Fixes: UTF-16 length of names (emoji surrogate pairs counted as 1 char -> record corruption; found by campaign cluster 'InternalException' on renames), Level 2 elevation constant exact (13.123359580052492), duplicate rename of one id ignored,
  rename-only commits, delete = header + record + zone records + ElemTable row + counts (+ Latest fill registry) (Gen.delete, gen_delete.py; del_fill_2024 passes vcheck).
- VISIBILITY: Revit's own API-created walls/lines also get created phase 'Phase 3' (id 7019) while every plan view of the template is set to 'Phase 1' (Show Complete) => nothing created via API is visible in those plans.
  Generated lines/walls now carry the Phase 1 id (64113, same in 2024 and 2026) in record, header parents and zone record. Probe: walls=6 curves=5 in plans Level 1, Level 2 and Site (z=0, cut plane 3.94 ft) - previously 0.
- Walls: formulas fitted from 60 Revit-made walls (3 levels, random directions/lengths/heights): files/wallfit.json (2024), wallfit_26.json (2026): 36 record offsets, 167 zone-record offsets (+8 min/max bbox offsets), all exact to 1e-7 (differences vs Revit: last-bit rounding and 1e-17 noise values);
  Latest wall registry = two lists (u32 count 0 -> N + N ids) at 85879/94413 (2024 ds0) and 86630/95420 (2026 o26_line). 2024 w1/w2 verified (volume check, bbox, plan visibility); 2026 w26 built, to be verified.
- Campaign: now a persistent unit (~/.config/systemd/user/rvtcampaign.service, Restart=always); STOP file only pauses; walls included in the scenario generator for both years.
- Deliverables: regen_all.py (28 files), verify_files.py (fresh Revit x {API audit off, API audit on, UI command line} + dump-vs-manifest check) running on a second overlay VM (CID 31, run 20261011-191338) -> campaign/deliver_results.tsv; passes copied to generated/clean/.

## M17 (20:10) VM/RAM policy + oracle role
- RAM warning from the user: killed both overlays (134646 12 GB campaign VM, 191338 verify VM); ONE overlay now: run 20261011-194452, CID 30, 6 GB, 4 vCPU. All users of it (campaign, deliverable verification, oracle exporter) serialise whole stages with campaign/vm.lock (guest.vmlock),
  restart Revit per stage and shut it down after each stage; guest.up waits while remote-host MemAvailable < 6000 MB (campaign loop too).
- Harness race found: guest.put/get used fixed /tmp names on remote-host, so two users overwrote each other's uploads (job file missing -> 'hang/crash' false failures, the koch4 audit 'flake' was this). Now unique temp names.
- New role: REVIT GEOMETRY ORACLE for reader/viewer sessions. jobs/geomdump.cs (+ geomexport.py) dumps per element solids/faces/edges/meshes/specials/family generative forms/profiles to ~/rvt-research/gt_geom/<year>_<file>.tsv (FORMAT.md to be written).

## M18 (20:45) oracle + rosetta progress
- gt_geom: 2024_ds0.rte, 2024_kwalls.rte, stair_run base/var done; FORMAT.md written. rosetta.py makes base+variant per feature (rosetta_features.py), output ~/rosetta/<year>_<feature>_{base,var}.rte + gt_geom TSVs. Units rosetta24 (stairs..grid_level), rosetta24b (house + family forms) queued sequentially (one VM).
- SCENES (user request 20:3x): honest plan. Stage A: rich scenes built by the Revit API in my VM (real Revit-saved, flagged API-built, NOT writer output) so a populated model exists now and doubles as template seed. Stage B: writer clones per class from these seeds (classes supported so far by the writer: levels, sketch planes, model lines, FillPatterns, walls; everything else MISSING).

## M19 (20:50) ACCEPTANCE.md / OBJECTIVES.md read
Writer/oracle items mapped: (1) gt_geom+rosetta: in progress, VM has Revit 2020/2024/2026 only, so oracle years = 2020/2024/2026 (2021-23,25 not available in my VM; reader must infer by schema continuity). (2) scenes: scenes_api.py (API-built, Stage A) queued after rosetta; writer-clone scenes = Stage B. (3)(4) campaign service, VM policy as M17. Queue: unit oraclequeue (scene house3, then corpus gt exports small first).

## M20 (22:15) extra Revit years parked
2021/2022/2023/2025: add-in installed + signed + ini set in my guest (setupyears.py), but Revit 2021 never exposed the agent port (diag21 hung, killed). PARKED as 'later'; oracle/rosetta stay on 2020/2024/2026 until rosetta + gt_geom + first scene are done. Rule: every VM/Revit step gets a hard timeout.
- ROOT CAUSE of 21:12-22:30 outage: install.ps1 -Years 2021.. rewrote every year's revit-ballet.addin to load revit-ballet.update\revit-ballet.dll (unsigned) -> Revit 'publisher could not be verified' dialog, no agent port, rosetta/campaign/deliver all failed ('api:no Revit port'). Fix: sign both revit-ballet\ and revit-ballet.update\ dlls for all years (fixsign). Lesson: never rerun the installer in my guest without re-signing both dirs; campaign results sc0077+ in that window are harness failures.

## M21 (23:20) Stage B groundwork (offline)
- classprobe.py SEED FILE lists what Revit adds to a seed per feature: house_base adds 5 SWall, 7 FamilyInstance (2 doors/3 windows/2 columns; 565-815 B records), SketchPlane+VarSketch+Floor (sketch 2.8 KB, floor 2.5 KB), RoomElem+LevelRoomPlan+RoomTag, TextNote, 4 LinearDimString, FamilySymbol x6 (9-11 KB, loaded types), PostedWarningElem. Each has exactly 1 zone record.
- pairdiff.py SEED BASE VAR pairs base objects with their (100,0,0)-translated copies in house_var to localise coordinate fields per class (first pass mostly shows id/stamp noise; needs 4-byte aligned, id-masked comparison next).
- Stage B status (honest): writer-built classes = Level, SketchPlane, ModelLine, FillPattern, Wall (fitted). Everything else (FamilyInstance doors/windows/columns, Floor, Room, TextNote, dims, FamilySymbol/types, views, sheets, MEP, ...) = NOT yet producible; next: id-masked pairdiff -> position fields -> clone door/window/column FamilyInstances (they reference an existing FamilySymbol + host wall id).

## M22 (01:30) Stage B (writer-built) results
Full protocol (offline vcheck + Revit 2024 API audit off/on + SaveAs/reopen equal + UI open + Revit geometry export compared to manifest) PASSED for:
- columns (genlib2.make_column; clone of Revit column, 12 in a grid; Latest id-lists updated incl. merged model list) - cols2_2024
- hosted windows+doors (genlib2.make_hosted_x; x-aligned, same host wall; Latest lists updated) - hosted2_2024: instances open and are positioned exactly, but the HOST WALL IS NOT CUT (wall record carries a cutout GStep+topology that the writer does not produce; Revit does not regenerate on open). tools/regen.py (Revit nudges walls + SaveAs) is queued as a workaround -> output would be Revit-saved, flagged as such.
- textnotes: textA/B (same length) pass; different length failed until offset-shift bug fixed (text2 queued).
- floors (rectangular, W>=D only; 8 linked records fitted from rosetta/floors12) queued as 'floors'.
Not writer-built yet: rooms, dims, wall cutouts, FamilySymbol/types, views/sheets, MEP, stairs/railings, topography, curtain walls, roofs, ceilings; levels/grids/walls exist (earlier) but only on the ds0 seed (not yet merged into house-based scenes).
Pipeline: pipeline/jobq.py (service jobq) runs queued jobs sequentially (pipeline/enqueue.sh NAME TIMEOUT 'cmd'); results pipeline/RESULTS.tsv, logs pipeline/logs/.

## M23 (01:55) First WRITER-BUILT scenes delivered
scenes/2024_writer_house1.rte (+37 elements) and 2024_writer_house2.rte (+48) PASS the full protocol (offline, API audit off/on, SaveAs/reopen equal, UI open, Revit geometry export vs manifest). Classes passing individually: columns, hosted windows/doors (uncut), text notes (variable length), rectangular floors (W>=D), walls, levels (on house-based seed via anchor-by-context registry offsets). Details in scenes/README.md.

## M24 (03:35) Stage B continues
- Wall-opening cutouts: probe showed Revit knows the new instances are hosted (Host=301553) but nudging them/wall does not change wall volume even with the wall header deletion list updated (hosted3). Still an open gap (cutout GStep + topology block per opening, +593 B/opening after first +982 B; see recdiff win1/win2).
- PASS (full protocol): columns, hosted windows/doors (uncut), text notes, rect floors, house1/house2. frame1/frame2 first run FAILED the manifest check (columns cloned from the cols_lv rosetta had a symbol-copy id that is a WINDOW copy in house_base: cross-file template ids must be remapped) - fixed (idmap InstInfoBase.m_symbolId -> 301581), re-queued.
- New writer pieces: fitgen.py (generic differential fitter), genlib2.make_inst_fit (columns on levels via files/colfit.json), floors on levels (floorslope.json), plan views (10-element group cloned from rosetta/view_sheet_base: make_planview), Mark/Comments string params for walls (add_params), tools/probe_host.py, tools/regen.py.
- Pipeline: jobq keeps queue; rosetta queued: all_types, roof_ceiling, rooms_lv, blend/sweep/mullion retries; gt exports of remaining 2020/2024/2026 corpus files queued (09xx).
- 03:50 PASS: views1 (3 named plan views, 10-element groups), params1 (Mark/Comments on walls verified via PINST rows), sheets1 (3 sheets + title block, 6-element groups). Refactored scenes.py to be year-aware (templates discovered from gt rows of the year's house_base; regression: frame1 output byte-identical). Queued: office5/tower20/campus3 scenes, params2 (shared project params of 5 storage types + values on walls), rosetta all_types/roof_ceiling/rooms_lv/walls_open_k/retries, 2026 rosetta core set, corpus gt exports.
- 04:30 DELIVERED (writer-built, full protocol PASS, 2024): scenes/2024_writer_{house1,house2,frame2,office5,campus3,tower20}.rte (+ README.md with per-scene content and gaps). Sheets (sheets1), views (views1), Mark/Comments (params1) pass as test files and are composed into campus4 (queued).
- Shared parameter finding: wall values for int/number/length/yesno raised InternalException on read until the per-kind ParamBinding was cloned with the definition (each ParamElemExternal template lists its own binding id; only the text template's binding was remapped). Fixed in genlib2.make_param (PBK); retest params2c queued. Also: Revit sorts value sets by SIGNED param id (negative built-ins first).
- 05:15 DELIVERED office6 (office + sheets + shared params of 5 storage types on walls) and campus4 (campus3 + 4 sheets): full protocol PASS. New in test: types1 (all 7 door types + simple window types via per-type symbol-copy import), rooms1 (RoomElem + LevelRoomPlan fitted from rosetta/rooms_lv; area/number checked against Revit), open1 (walls with 1-4 hosted windows, cutout block fitted from walls_open_k2; checks wall volume < full prism). Rosetta new: all_types (57 instances), walls_open_k/k2/geom, rooms_lv, roof_ceiling (template had no RoofType: retry from Default_M_ENU.rte), blend/sweep retry.
- 06:05 WALL CUTOUTS WORK (partially): genlib2.make_wall_open clones a Revit wall-with-k-windows record (k=1..4, 60 ft wall along +x at level 1) and fits the cutout block per window position (files/openfit_walls_open_k2_base.json); the hosted windows are produced with make_inst_fit (winfit_open.json). Revit export: k=4 walls at y=140/215/295 have volume 267.792 = Revit's own value; k=1,2,3 walls volumes reduced accordingly. Regime issue found: records differ (discrete flags) when hypot(60,y) > 256 ft; template is chosen per regime. First attempt at y=255 used the wrong regime and produced a garbage volume - fixed, retest open2b queued. LIMITS: only walls of this exact shape (length 60, along +x, level 1 z=0, height 10, type 'Interior - 138mm', one window type, k<=4); other geometries need walls_open_geom fits (rosetta queued).
- ROOMS: RoomElem+LevelRoomPlan clones open and are named/numbered correctly, but Revit reports area 0 (not enclosed); nudging walls does not fix it. Probing whether new API rooms enclose in the same walls (unjoined corners) - walls made by make_wall have no corner joins.
- types1 PASS (7 door types + 8 simple window types). fitout1 passes everything except the rooms (area 0).
- 06:45 LADDER delivered to scenes/ (all 2024, Revit-checked): house1, house2 (1 storey / 3 levels), frame2, office5, office6 (+sheets+5 shared params), campus3 + campus4 (3 buildings, 4 sheets), tower20, fitout1_roomsByRevit (types, params, views, sheets; ROOMS BY REVIT finishing step). Missing from the requested ladder: topography in campus, MEP, furniture/families (template has none), roofs/ceilings, stairs/railings, curtain walls. Years: 2024 only. Open: wall-cut generality (open3 sweep), rooms by writer, 2026 scenes (rosetta queued), 2020.
- 06:50 open3 sweep (32 cut walls, random window positions, k=1..4, y 0..442): k=1,2,3 -> 24/24 walls have exactly Revit's expected volume (271.426/270.215/269.004); k=4 -> 8/8 for y<252 ... and 3 of 8 for y>256 (garbage volume on 5): the (k=4, y>256) template/fit is unreliable; scenes assert k<=3 or y<252 (genlib2.make_wall_open).
- 07:00 office7 delivered (25 upper-level windows). Decision: general cut walls (any direction/length/level) NOT pursued further now: windows/walls records switch variants by position regime (579/581 B beyond ~75 ft, flags beyond 256 ft) so each regime needs its own sample set; documented as open item. Roofs/ceilings rosetta still failing (NewFootPrintRoof null arg even from Default_M_ENU.rte) - open.
- 07:55 2026 PORT: scenes.py now year-aware (templates discovered from the year's rosetta + gt: house_base classes, param/view/sheet group ids relative to the first new id, majority-length window template, lazy all_types); 2026 fits derived (files/*_2026.json: floors, columns, windows, doors); 2024 regression byte-identical (frame, campus3). 2026 scenes built (offline vcheck PASS vs rosetta/2026_house_base.rte): frame2, house_lv, office5, tower20, campus3, campus4, office6 (+office7 in progress); Revit-2026 protocol jobs queued (0049/0060-0065). Not yet 2026: fit-out (needs all_types/rooms_lv 2026, queued), open (cut-wall fits are 2024 only).
- 12:20 REBOOT RECOVERY: remote-host was down 08:57-12:07 (reboots). Restarted jobq + deliverd as transient units (jobq now tolerant of a missing queue file), guest Revit processes downed (VM ci-20261011-194452 alive, 6.5G), rebuilt 2026 campus4/office6/office7/campus5 (their files were being written at 08:57). Campaign service NOT restarted (it competes for the single VM). Queue intact (2026 house_lv/office5/tower20/campus3, campus5_2024, rosetta 2026 more/roof, deliverables, corpus gt exports).
- 12:55 NEW ROLE (user): oracle service for session rvt-sheets (~/src/rvt-sheets): requests arrive in ~/rvt-research/NEEDS-FROM-ORACLE.md; answers in gt_geom/ or the folder named. First tool built: jobs/viewdump.cs + viewexport.py -> ~/rvt-research/gt_views/<year>_<file>.tsv (rows FILTER, VIEW, CROP, VRANGE, V3D, VFILTER, VCAT, VEL, VELCOUNT/VELS(--els), VTPLPARAMS, SHEET, TITLEBLOCK, VIEWPORT, SCHEDINST, SHEETEL). Reader's material request (gt_mat) in progress (matdump.cs fixed: DoubleArray via reflection). Writer: viewport-on-sheet rosetta (sheet_viewport, sheet_viewport_pos) queued - in the first rosetta the plan placed on the sheet changed NO existing record and added no new element, so the placement lives elsewhere (to be found by diff).
- 2026 scenes PASS full protocol (after PARAM_PTR fix): campus4, house_lv, office5, office6 (frame2 earlier); tower20/campus3/office7/campus5 running.
- 13:50 view rosetta (2026, requested by rvt-sheets): files rosetta/2026_view_{a_viewport_move,b_scale,c_crop,d_range,e_category,f_filter,g_element,h_template,i_detail,j_phasefilter,k_annotations,l_section_schedule}_{base,var}.rte all created (base scene: level VR1 z=20, 4 walls 20x14 Mark A on the first, door, window, floor, plan 'VR plan' 1:100 Coarse cut +4ft on sheet V-100 with title block, viewport (1.0,0.7)); (k) dimension had failed -> re-run queued (0048) with wall-face references; viewdump of every file queued (0047/0049) -> gt_views/<file>.views. gt_views/ also holds viewdump of 7 corpus/rosetta files (done 12:50-13:00).
- 14:20 VIEWPORT ON SHEET (research): 2026 view_sheet base vs var shows placement = ONE new element of class Viewport (303717, after the title block) + edit of the placed view's DBViewPlan: rec DBView.m_sheetViewportElemId -1 -> viewport id (same length) and header +38 B (parents lists). Nothing in the sheet record. In 2024 the placed viewport element has an id (gap in ids) but no decodable record (decoder/ElemTable mismatch) - 2024 viewports not yet understood. Plan: clone the 2026 Viewport record, fit centre/box/label offsets with rosetta sheet_viewport_pos (2026 queued 0056c), patch the plan view rec+hdr.
- 14:30 RULE (user): anything above ~1-2 min of CPU goes to remote-host via ~/.local/share/offload/h1run (remote-host only for edits/quick tests). Killed the runaway python (PID 159826: rosetta sheet_viewport diff via heredoc, 58 min at 99% - stray from 13:12; the O(n^2) adiff.ops on 131 KB streams). Stream/record diff tools (tools/svdiff*.py, idscan2, streamdiff) take minutes: run them via h1run, or keep scans to targeted ids. Revit/VM jobs are not remote-host CPU.

## M25 (2026-10-12 19:00-22:45, c4-writer on account claude4) viewports, annotations, grids, CLI
- 2026 VIEWPORTS ON SHEETS (writer): decoded field-level (PROGRESS.md 18:43). vports1_2026 + anno1_2026 + spec_example_2026: FULL PROTOCOL PASS + viewdump VIEWCHECK bad 0 (Revit lists every writer viewport on the right sheet showing the right plan). Box centre = m_offset + scale*view outline centre; writer estimate within 0.009 ft when the outline guess is right, 0.3/2.2 ft off when not (fixed rule in rvt_write.model_centre).
- 2026 VIEW ANNOTATIONS (writer): detail lines (5) + view text notes (2) in a plan: PASS, OWNED rows in Revit's viewdump match ends/text/position exactly.
- GRIDS (writer, 2024): straight grids any direction: grids1_2024 PASS (9 grids, Revit GRID rows: names + endpoints exact). 2026 grid rosetta done; grids1_2026 queued.
- 2026: tower20 + campus3 PASS; fitout1 (types via all_types 2026 after IntegerValue->Value fix; rooms by Revit finishing pass) + campus5 (topography_shift 2026 rosetta made) queued.
- 2024 viewports: Revit 2024 Viewport.Create returns null (CanAddViewToSheet=True, transaction commits) in the ds0-based rosetta; 2026 same code works. Retry with Regenerate + view content queued (0074b).
- ROOFS/CEILINGS: plan = rosetta roofs12 on seed house_base: RoofType + CeilingType copied from Default_M_ENU (CopyElements), 12 flat roofs + 12 ceilings (variant on level z=12) -> fit like floors12; writer will import the copied type records. Queued 0075/0076.
- PRO CLI: rvt-write (rvt_write.py) + WRITER.md: JSON spec -> .rte; validation with clear errors; example spec passes the full protocol (2026).
- ORACLE: texture bitmaps (~/.cache/rvt-textures), fmatall for 6 files (gt_mat/*.fmatall.tsv), corpus gt exports 0901-0909 done.

### Regression matrix (writer, full protocol = offline vcheck + Revit audit off/on + SaveAs/reopen + UI + geometry/view check)
| class | 2024 | 2026 |
|---|---|---|
| levels | PASS | PASS |
| walls (straight, any level, marks, shared params 5 kinds) | PASS | PASS |
| floors (rect W>=D, any level) | PASS | PASS |
| columns (between levels) | PASS | PASS |
| doors/windows (7 door + 8 window types, uncut) | PASS | fitout1_2026 queued |
| wall cut for windows (60 ft +x wall, level 1, k<=3) | PASS | not fitted |
| text notes (model) | PASS | PASS |
| plan views | PASS | PASS |
| sheets + title block | PASS | PASS |
| viewports on sheets | Revit API rejects (rosetta) | PASS |
| detail lines, view text | - | PASS |
| grids | PASS | queued |
| topography | PASS (campus5) | queued |
| rooms | Revit finishing pass only | queued (finishing pass) |
| roofs/ceilings | rosetta queued | rosetta queued |
| stairs/railings/curtain walls/MEP/groups/worksets | rosetta only / not started | same |

## M26 (2026-10-13, c4-writer) shift objects, 2024 viewports, grids status
- STAIRS / RAILINGS / CURTAIN WALLS (writer, both years): genlib2.GroupShiftTpl + Scene.shifted(feature,dx,dy): clone every record of a Revit-made object (rosetta <year>_{stair,railing,curtain}_shift_{base,var}, var = base moved by (+100,+50)), shift all (dx/dy) double fields, remap ids. shift1 scene (2 copies of each at offsets 0/0 and 30/0 | 0/20 | 0/30): FULL PROTOCOL PASS 2024 and 2026 (236 new elements each); Revit geometry export of every copy equals the original solids moved by the offset (stageb_check 'shifted': 28+35+29 solids per copy compared). Shape fixed (straight 15 ft stair L1->L2 with its 2 railings and supports, 20+8 ft railing, 24x12 ft curtain wall 4x3 + 17 mullions), position free. Exposed in rvt-write spec (stairs/railings/curtain_walls with offset).
- 2024 VIEWPORTS: Revit refuses to place an EMPTY plan on a sheet; with content (detail line) Viewport.Create works. 2024 viewport record = 240 B (no m_viewPosition); VportTpl now reads rosetta 2024_sheet_viewport2_var. vports1_2024 FULL PASS + viewdump VIEWCHECK bad 0. (office8_2024 needs 2024_view_k_annotations rosetta: made, job 0082.)
- GRIDS: 2024 PASS (grids1s: 9 grids; registry in Global/Latest = 2 id lists, sorted merge: genlib2.grid_anchors/grid_registry). 2026: FAILS (CorruptModelException) even for ONE grid that is an exact clone of Revit's own grid with a new id (variants grid1b/c/d, with and without the Latest registry): not geometry, not name, not registry. Revit's own 2026 file stores new Grid records inside the datum-class region (offset ~0.95 MB, before new Levels), not at the end of the partition like my writer appends; 2024 shows the same but accepts the append. Open: class-region placement for 2026 Grid.
- ORACLE: rebar (gt_rebar), box-only (gt_geom/..boxonly.tsv: all 91 have no visible geometry), fmatall, textures: all answered.
- ROOFS/CEILINGS: rosetta roofs12 (2024+2026): group of 22 records per roof+ceiling pair (ProfileRoof, 4 CurveElem, 10 LinearDimString, SketchPlane, VarSketch, Ceiling, 4 CurveElem); fit by fit_roofs.py leaves ~80 unexplained doubles (nonlinear/other-regime offsets). Extended-feature refit stopped to free the remote-host slice for c4-geometry (fid8).
- 2026-10-13 CHECKER HARDENED (stageb_check 'shifted'): the earlier shift1 PASS accepted any copy whose solids matched EITHER shifted or unshifted positions. Now each copied solid is compared against what Revit itself did in the rosetta variant (world-space solids must move by (dx,dy), local-frame/nested solids must stay) and every instance transform origin must move exactly as in the rosetta pair. shift1 (2024+2026) and roofs2 re-pass: 28 stair / 35 railing / 29 curtain solids and 27/36/29 instance transforms per copy verified; roofs and ceilings (roof_shift rosetta, types imported once and reused by copies) placed with offsets 0/0, 40/0, 0/40.
- GRIDS 2026 bisect: exact grid clone added to 9 different 2026 rosetta seeds opens fine (cols_lv, params_wall, rooms_lv, all_types, topography, wall_types, view_sheet, floors12, room, and the rosetta's own o26_line); it FAILS only on seeds house_base and hosted_lv_base (Revit-made walls with hosted doors/windows). Open: what in those seeds conflicts with a Grid record.
- 2026-10-13 23:5x: Revit start hung again on 'publisher of this add-in could not be verified' (add-in dirs unsigned again after someone reran the installer in the guest); fixsign.py re-signed all years; jobs 0100-0102 had run against the dialog (no Revit port).
- 2026-10-14 GRIDS 2026 deep dive (parked): the failure is specific to seeds house_base / hosted_lv_base. Revit's own file (house_base + 1 grid via API, rosetta grid_house) differs from house_base only by: new Grid element, GCSTracker (76368) + new grid moved to the FRONT of every chain (header/record/item), GCSTracker's ElemTable row mid-episode 522, new episode 522 in DocumentIncrementTable (+218 B record), History +17 B, Latest (2 id lists + 'last grid name' cell '0'->name), BasicFileInfo/Contents/ProjectInformation/partition stream renamed 64->65. tools/grid_native.py rebuilds that file from Revit's own element bytes through my writer; with partition + Global/{DIT,History,Latest,ElemTable} decoded-identical to Revit's file (ndiff 0), it still raises ModificationForbiddenException on open (control: Revit's own file opens). Not caused by: geometry, name, registry, regen history, record order, ElemTable row, History padding, Contents/BasicFileInfo/ProjectInformation (each tested). Open: something in the raw stream/page encoding. 2024 grids + all other classes unaffected (frame1 regeneration byte-identical to the delivered scene).
- Writer infrastructure kept from this: rvtgen.commit handles deleted+added elements (hdr_dn, ElemTable count), REC_SKIP / MOVEGCS experiment hooks (env-gated, off by default).
- 2026-10-14 FINISHING PASS for openings: tools/finish_openings.py (Revit re-creates every hosted door/window via NewFamilyInstance at the same point): fitout1_2024: 20 instances, maxerr 0, wall volume 2927.66 -> 2738.36 (openings now cut for ANY geometry). Integrated as rvt-write finish --openings/--rooms. Output file generated/stageb/fitout1_open_2024.rte (Revit-saved, flagged).

## M27 (2026-10-14) Revit finishing pass: rooms, openings, grids, annotations (all years)
- ROOT CAUSE of writer rooms 'area 0': Revit's cached PlanTopology of a level does not know writer-made walls until they are touched (nudge +0.01 ft and back, regenerate). With that, NewRoom encloses correctly (tested: new 40x26 room on Level 1, was area 0 before).
- tools/finish_all.py (rvt-write finish): ONE Revit session over a writer file: openings (re-create hosted doors/windows: cuts every wall opening for any geometry; fitout 20 instances max error 0, wall volume 2927.66 -> 2738.36), rooms, grids (the 2026 grid solution), dimensions (walls/grids), tags (family copied from the default template when the project has none; the guest has no English library), text, detail lines, filled regions, viewports. Test on spec_example (2024 and 2026): made openings 7, grid 2, room 1, dimwalls 1, dimgrids 1, tag 2, text 1, dline 1, fregion 1, failed none; viewdump of the 2026 result lists DetailLine 2, FilledRegion 1, IndependentTag 2, LinearDimension 2, TextNote 4, Viewport 1 in the plan.
- Manifest now carries 'names' (walls/levels/views/sheets name -> id) so FINISH.json can use spec names; vcheck/stageb_check ignore that key.
- Years 2021/2022/2023/2025: yearprobe: Revit starts but the agent port never appears in 600 s (2022, 2023, 2025, 2021) - those years stay parked.
- Reader cross-check tool tools/reader_check.py (shifted objects through rvt_geometry); the reader tree changed (roofs/ceilings now supported per c4-geometry), my cached call was stale.
- 2026-10-14: blend + sweep family rosettas now work (2024+2026): blend needs the top profile drawn at its z (same-z profiles throw InternalException code 1); sweep needs a vertical sketch plane (path in the XZ plane, profile in XY at the path start); horizontal sketch planes raise ArgumentException. Files rosetta/{2024,2026}_fam_{blend,sweep_arc_path}_{base,var}.rte (+gt_geom).

## M28 (2026-10-15, c2-writer) speed, 2026 page-layout bug, door outlines, pure-writer rooms
- SPEED: rvtgen.template/locate/commit replaced Python byte-by-byte scans with bytes.find (same first-match rule; output byte-identical), ElemTable rows cached, GroupShiftTpl learning pickled in ~/.cache/rvt-write. full scene 4.5 min -> ~30 s, 4-wall scene 40 s -> 9 s.
- REPRODUCIBLE: shared-parameter GUIDs = uuid5(kind:name) unless the spec gives `guid` (was uuid4).
- 2026 "CorruptModelException (CArchiveException 105)" on small additions (one text / level / plan / 4 walls on house_base) and the M26 "2026 grids" failure: our rebuilt partition payload was SHORTER than Revit's (tighter gzip), so it lost a full page and got a computed last-page size that Revit 2026 rejects. wledit._shrinkpad zero-pads payloads to the seed's length (env SHRINKPAD=0 disables). Bisect: generated/bis26*/ (tools/bis26.py), jobs 0140b/0143/0149/0149d. grids1_2026 (9 grids) now FULL PASS (0149f).
- DOORS: every writer door had a Revit bbox far from its wall: door_lv's fit explained the item-outline y with x (rosetta doors moved along a diagonal), and make_hosted_x never moved the item's cached outlines (house1/house2/types1 doors+windows). Fixed; stageb_check requires origin y (0.25 ft) and that Revit's bbox contains the requested point. All door scenes rebuilt: house1/house2/types1/house_lv 2024, house_lv/spec_example/spec_example2 2026, fitout1 (+finish) both years: PASS.
- ROOMS BY THE WRITER (no Revit): two missing pieces found by diffing Revit's own "touch"/"add room" saves (generated/roomx): (1) Revit only encloses rooms by JOINED walls (CurveDriver join info + JoinEnd geom steps): Scene.room_box clones the 4 joined walls of a Revit-made rectangle, doubles fitted per wall role over rosetta rooms_lv (tools/fit_joinwalls.py, 12 samples excluding rects 4/6 whose cached BRep edge order differs; rec/hdr fully explained); (2) every level with rooms needs an entry (level id, LevelRoomPlan id, nextCircuitId) in element 441 AllPlanTopologies + header lists (levels/plans in m_deletion, rooms in m_regenOnly and m_nonDetermRegenChildren): Scene._apply_plan_topologies via the new rvtgen.replace_existing (minimal byte spans per gzip member; keyed past the record end because 441 is the first header and the first record, where commit inserts). roombox1: Revit room areas 264.757/318.939/373.122 ft2 = exact interiors, both 2024 and 2026 (0149e/0149g). CLI key `rooms`. fit_rooms.py year-aware (files/roomfit_2026.json).
- FULL SCENES (specs/make_full.py): every writer class incl. a writer room, both years FULL PASS + finishing pass 0 failures. Viewport centre estimate now includes L1 shift objects/topography/grids (L1 box was 0.24 ft off).
- Pipeline: deliver.py and regression_matrix.py understand full_job.sh; the matrix takes the latest run by mtime; stageb_job keeps 40 lines.

## 2026-10-16 (c5-writer) validity pass: pick + phase, complex families, corpus exports
- Root causes of the user's 2024 bugs (see HANDOFF-c5-writer.md): wrong spatial pick key in wall/floor items (hover/select) and seed created in Phase 3 vs Phase 1 views (invisible). Fixed in the writer; protocol step 6 (tools/pickwalls.py + pickcheck.py) added; scenes/REGRESSION.md now has a "3D pick" column.
- Rebuilt + PASS (full protocol + PICKCHECK) in 2024 and 2026: tower20, house_lv, house1/2 (2024), frame2, office5-8, campus3-5, roombox1, fitout1, shift1, roofs2, vports1, anno1, grids1, topo1, full. shift1 needed phase+key in make_group_shift.
- Revit-made copies (rosettas) also miss balusters/one door in the pick test: ray artefact, not required.
- Family sweeps: profile must be drawn in the XY plane (z=0, relative to path start). 12 complex-geometry rosette families done for 2024 and 2026 (revolve, sweep, swept blend, blend, voids).
- Corpus exports for c5-sheets done (Structural 2024/43 + 2026/55, Facades 2024/46 + 2026/58, 8 views for Facades) + small dumps (*.small.tsv).
- Infra: guest signing cert expires after 2 days; guest.fresh re-signs automatically.
- Still old (Phase 3 seed, old keys): classtests/ except params1, params2, sheets1, types1 (rebuilt, PASS), house3 (roomsByRevit, openingsByRevit rebuilt from the new scenes 2026-10-17), grids1r/s, finished_spec_example (spec_example2 rebuilt, PASS).
- 2026-10-17: pickwalls/pickcheck now also cover roofs, ceilings, stairs, railings, curtain panels (required: roofs, ceilings, stairs, curtain panels). It exposed old roofs2 (built before the make_group_shift phase fix): 3 roofs + 3 ceilings in a later phase = invisible; rebuilt roofs2 2024+2026 PASS and delivered. full/spec_example2 (rebuilt after the fix) already PASS incl. roofs/stairs.
- 2026-10-17: pure-writer linear dimensions work on Revit-regenerated walls (tools/add_dimensions.py), 2024+2026 protocol ok.
- 2026-10-17: dims2 scene (pure-writer dimensions on joined room_box walls) PASS 2024+2026.
- 2026-10-17: pure-writer filled regions (regions1) PASS 2024+2026; scene spec key filled_regions.
- 2026-10-17: scene spec key dimensions (room walls "<room id>.west" etc.) + filled_regions; specs/dims_example_<year>.json PASS full protocol 2024+2026; copied to scenes/classtests/*_writer_spec_dims_example.rte.
- 2026-10-17: reader/sheets check of pure-writer annotations: rvt-sheets pdf renders scenes/2024_writer_dims2.rte (dimension texts 6235/4406 mm = Revit's values, witness lines) and 2024_writer_regions1.rte (4 crosshatch regions at the right places) correctly.
- 2026-10-17: 2026 classtests params1/params2/sheets1/types1 built (PASS + PICKCHECK PASS) -> scenes/classtests/.
- 2026-10-17 11:40: house1/house2 openingsByRevit (2024+2026) rebuilt, PICKCHECK PASS, copied to scenes/. HANDOFF to claude3 written.

## 2026-10-17 (c3-writer, claude3) takeover + review exports + redelivery
- Review exports for c3-qa: tools/review_export.py + jobs/reviewexport.cs (PNG 2400 px for every View3D, a created 'Review Iso' when the file has none, plans, section, elevation, sheets; cameras.tsv) -> ~/review-compare/revit/<file>/ (14 folders: Snowdon Structural 2024/43 + 2026/55, writer house1/office7/tower20/campus4 both years, 2024 house_lv, 2026 view_a/b/c rosettas).
- Verified in Revit 2024 3D (img of house_lv): seed house walls/doors/windows AND writer box both draw (user task B fixed on the oracle side).
- Redelivered scenes/*.rte (non-legacy) to remote-host ~/wl-scenes and dev VM CID 3 Desktop\rvt-write-lab\scenes (scp over vsock via remote-host); files locked by the user's open Revit: 2024_writer_house_lv, 2024_writer_tower20, 2026_writer_frame2 -> delivered as *_v3.rte.
- 2026-10-17 (c3-writer) NEW SHIFT CLASSES: beams (2 UB305x165x40 at z 10), wall + continuous wall foundation, MEP (1 duct + 1 pipe), model groups (2 walls): rosettas {2024,2026}_{beam,wallfound,duct,group}_shift_{base,var} (rosetta_features.py F[...]), spec keys beams / wall_foundations / mep / groups (offset [dx,dy], documented in WRITER.md). Scene mcls1 (2 copies each, offsets 0/0 and 40/0), both years: vcheck PASS, API audit off/on ok, UI ok, geometry check per copy (solids equal Revit's rosetta moved by the offset; beam instance transforms exact) PASS, PICKCHECK PASS (4 framing hit). scenes/{2024,2026}_writer_mcls1.rte, specs/mcls1_<year>.json. Note: 2024 group base gt export flaked on the Revit client read timeout 4 times; a direct geomdump run worked.
- 2026-10-17 (c3-writer) FLOORS: the W>=D limit is lifted: portrait/square rectangles (10x30, 20x40, 25x25, 8x9 on L1/L2) full protocol PASS 2024+2026 (API off/on, UI, geometry check, PICKCHECK). scenes/*_writer_floors_portrait.rte. Review PDFs for c3-qa (Revit 2024 in-memory upgrade of the 2020 Commercial/Residential files) in gt_views/2020_*/<id>.pdf; tools/review_pdf.py.
- 2026-10-18 (c3-writer) ORACLE SCENES for c3-vg + fam_save: tools/vg_scene.py YEAR NAME (jobs/vg_{filters,hide,discipline,phases,templates,worksets,links}.cs, prelude vg_prelude.cs; extra dump rows jobs/vgdump.cs: ORDERED_FILTERS, EOVRALL, HIDDEN, PHASEELEM, WORKSET/WSVIS/WSELEM, LINKINST/LINKTYPE/LINKOVR, DOPT*) 2024 done, outputs gt_views/2024_vg_*; findings in ~/src/rvt-sheets-vg/NEEDS-FROM-ORACLE-REPLY.md (API limits: no filter-order setter in 2024, LinkVisibility.Custom not settable, no design option creation; Snowdon L2 dims 595385/6 not drawn because their references are outside the view). tools/fam_save.py (jobs/famsave.cs) EditFamily+SaveAs of every editable family -> gt_fam/ (2020/18: 41 families via a 2024 upgrade). Also new rooms_multi rosetta 2024 (3 levels with 2/3/1 rooms; LevelRoomPlan per level grows by 812 B per room: decode pending for multi-room writer).
- 2026-10-18 (c3-writer) markers scene (2024_vg_markers): elevation markers are per-plan visibility (see NEEDS-FROM-ORACLE.md); HANDOFF.md refreshed.

## 2026-10-19 (c6-writer, claude6) MULTI-ROOM PER LEVEL
- genroom.py merges N one-room LevelRoomPlan records into one level plan (layout decoded from rosetta rooms_multi: 188 B head, 4N segments x124, 2N circuits x144 in REVERSE room order, N components x20, room list, 8 B tail; room cachedCircuitId = 2*(N-1-j); AllPlanTopologies nextCircuitId = 2N). Round-trips Revit's 2- and 3-room plans byte for byte. Scene.rooms_level + spec key `rooms` (several disjoint rooms per level, >=1 ft apart).
- specs/rooms_multi_{2024,2026}.json (levels M2..M4 with 2/3/1 rooms): vcheck PASS, API audit off/on ok, UI ok, 6 room areas = Revit's interiors (225.666/115.755/110.21/109.755/91.119/185.029 ft2, 0 bad of 67 ids), PICKCHECK PASS, both years. scenes/classtests/{2024,2026}_writer_roommulti1.rte. NOT yet redelivered to the dev VM (remote-host VMs down since 2026-10-19 reboot).
- Gotchas: an `rvt-write scene` run was killed with rc=137 twice on 2026-10-18 (peak RSS is only ~0.7 GB; ./rvt-write works normally, rc=0 on 2026-10-19), so the kills were most likely remote-host's memory guard during memory pressure; just rerun. stageb_job verify timeout raised 3300 -> 14000 s (lock waits behind other agents killed the first run before the geometry check).

## 2026-10-19 (c6-writer) FREE-SIZE ROOFS (2024, offline part done; Revit protocol pending: VMs down)
- Unexplained roof-fit doubles decoded: the ProfileRoof item holds 8 edge blocks (stride 113 B from offset 736; groups of 4 with fields at +0,+8,+16,+32,+40 and +0,+8,+32,+40,+48), each a fixed pattern of {0,W,D}; only the BLOCK ORDER varies between Revit's samples (arbitrary, probably pointer order; 40x26, 36x18, 44x30 share the identity order). Every other unexplained double (about 40 offsets in 15 roles) is one per-sample stale value in {0,-2,2} (and a constant -2.508 at ceiling item 170): not geometry, template bytes kept.
- genlib2.make_roof_group + Scene.roof(x0,y0,W,D) (W > D, level 1) clone the roof_shift group and set doubles from files/rooffit_2024.json (+ canonical block order); spec key roof_rects; stageb_check 'roofs' (bbox = rectangle, volume > 0). specs/roofs3_2024.json (40x26, 17x11, 55x23.5): vcheck PASS 0 errors, 82 new elements. Own reader (rvt_geometry.element_geometry): bbox of all three roofs EXACTLY the requested rectangles, z 0..0.98.
- Pending when VMs return: pipeline/hold/1210_scene_roofs3_2024.sh (full protocol + pick check) -> move to pipeline/queue. 2026 needs ROOF_FIRST[2026] + rooffit_2026 refit; D>W and levels above L1 not covered.
- 2026-10-19: reader check of scenes/classtests/{2024,2026}_writer_roommulti1: all 6 RoomElem decode with bbox W-0.45 x D-0.45 x 8.0 ft (interior to the wall faces), consistent with Revit's areas (A1 19.55*11.55=225.8 vs 225.666).

## 2026-10-19 (c7-writer, claude7) takeover; overlay VM restarted
- remote-host overlay VM (CID 30) restarted (cmd in HANDOFF.md). Parked jobs run: 1210 roofs3 2024 PASS (API audit off/on ok, pick 0 misses), 1211 roofs3 2026 PASS, 1212 regress dims 2024 PASS. scenes/{2024,2026}_writer_roofs3.rte + 2024_writer_regdims.rte + roommulti1 staged in remote-host ~/wl-scenes. Dev VM (CID 3) is NOT running (GPU VM, user's), so the dev-VM copy of the redelivery is pending: scp from ~/wl-scenes to Desktop\rvt-write-lab\scenes once it is up.
- 2026-10-19: scenes/REGRESSION.md regenerated (91 scenes, 75 PASS, 0 FAIL listed).

## 2026-10-20 (c7-writer) PORTRAIT ROOFS (D > W), 2024+2026
- New rosettas roofs12p (rosetta_features.py, 12 portrait rectangles; var on level z=12), fit by fit_roofsp.py on remote-host -> files/rooffit3p_{2024,2026}.json. genlib2.make_roof_group picks the fit/canonical block order by orientation (roof_canon(year, portrait)); spec validator now only refuses square roofs.
- specs/roofs4_{2024,2026}.json (26x40, 11x17, 23.5x55 portrait + one 40x26 landscape): vcheck PASS 0 errors both years; own reader bbox of all 4 roofs in each year EXACTLY the requested rectangle (z 0..0.984).
- Revit protocol queued (pipeline/queue/1310_scene_roofs4_*): remote-host was unreachable ("No route to host") on 2026-10-20 00:10, so it is pending; jobq will run it when the VM is back (remote-host + overlay VM CID 30 must be restarted: see HANDOFF.md).
- Gotcha: remote-host memory guard kills rvt-write (rc=137) under 3.5 GB free: build on remote-host (tools/h1_build.sh pattern; rosetta *.rte and write-lab/files must be rsynced there by hand, h1run sync excludes *.rte).
- 2026-10-20 UPPER-LEVEL ROOFS: spec `roof_rects` takes `level` (name); make_roof_group maps level 355 -> target level id and adds the fitted z slopes (rooffit3p zslope) x level elevation. specs/roofs5_{2024,2026}.json (two roofs on level R2 z=14, one on L1): vcheck PASS, own reader bbox z 14.0..14.984 (R2), 0..0.984 (L1), xy exact. stageb_check also checks bbox z. Revit protocol queued 1311_scene_roofs5_*; remote-host still unreachable.
- README.md added (entry point for the CLI deliverable).
- 2026-10-20 15:35 (c7-writer): remote-host back; overlay VM CID 30 restarted (HANDOFF.md cmd). roofs4 (portrait) and roofs5 (upper-level) PASS the full Revit protocol in 2024 AND 2026 (API audit off/on ok, UI ok, manifest check incl. bbox z, PICKCHECK 0 misses). Needs generated/stageb/<name>_<year>.rte copies before queueing stageb_job (jobs 1310/1311).

## 2026-10-28 (c8-writer, new session on remote-host)
- Oracle: viewwall probe (jobs/viewwall.cs) answered the c8-sheets L3/L4 wall-hatch request in NEEDS-FROM-ORACLE.md; compile lesson: ParameterFilterElement has no PassesFilter in the 2026 API (cost one extra vm.lock wait of ~5 h; the lock is unfair, 5-6 agents compete).
- State check: scenes/REGRESSION.md has 0 FAIL; 2026 tower20/campus3/campus5 and fitout are PASS; viewports exist for 2024+2026. Real gaps left: free-shape stairs/railings/curtain walls, general door/window wall cuts, free-position rooms by writer, blend/sweep family rosettas, worksets/design options.
- remote-host MemAvailable is ~3-4 GB (other agents): no scene builds or new VM VMs until it exceeds 6 GB.
- 2026-10-28 (c8-writer) wall-cut general case, status measured from files/openfit_geom.json (fit_open_geom.py, 2024 rosetta walls_open_geom_base, one window at 0.4): window instance items fit fully (win1-3: 11 terms, 0 unexplained; win0: 1 unexplained); the WALL record fits leave unexplained doubles: rec 6 per direction, item 61/99/64/59 of 170 for dir 0..3, hdr 0. Not referenced by any writer module yet. Next: refit with extended features (products with direction sign, L*H, hp*H, position regimes) on remote-host, then compare geom2 (near-origin) before wiring into genlib2.make_wall_open. Blocked now by remote-host RAM (~4 GB) and the remote-host gate (MemAvailable 8.4 GB < 11 GB).
- 2026-10-29 (c8-writer) savegate matrix: 2024 full+colmove OPEN ok (retry5), 2026 example+colmove OPEN ok. Revit 2024 guest kill rate ~50% per open (not content); api_stage retries 5x; vmlock is FIFO + memory gate before flock; tools/mini_open.py bisect tool. Open: root cause of the kill (guest RAM 6 GB?).
- 2026-10-29 (c8-writer) WALL-CUT general case, measured with the new 2026 geom + geom2 rosettas (fit_open_geom3.py 2026, 12 samples/direction, 6 s on remote-host; files/openfit_geom3_2026.json): direction +x: all 12 wall records are the same length (4087 B), fit 25 rec / 170 item doubles, still 6 rec + 61 item doubles unexplained (nonlinear/other features; same offsets as with 6 samples). Directions +y, -x, -y: the wall record LENGTH VARIES between samples (+y 4087..9146 B, -x 4087..10905 B, -y 4087..6339 B), so the wall record is variable-structure there (extra sections depending on orientation/position/length) and a linear fit per offset cannot work; window instance records have 2 regimes (571/573 B). Conclusion: general cuts need a structural decode of the variable part (which sections appear for which wall), not more samples. Next: diff one +y record of length 9146 against the 4087 one (section boundaries) before any more fitting.
- 2026-10-29 (c8-writer) joined-wall record diff (2026 geom2, wall 16 (4087 B, isolated-like +x) vs wall 17 (9146 B, +y that crosses its neighbours)): ~5000 B inserted in 10 blocks (24, 604, 2024, 156, 218, 224, 880, 44, 69, 789 B) at offsets 478..4035 of the 4087 B record = per-join/neighbour sections. Not worth decoding before the isolated-wall fit (geom3) works. QUEUE-c8-writer.md created (15 items).
- 2026-10-29 (c8-writer) WALL CUTS, isolated walls (2026 rosetta walls_open_geom3, 48 walls on a 110 ft grid, ISOLATED=1 fit_open_geom3.py 2026, 8 s): wall record length is the same 4087 B in ALL four directions (the variable lengths seen in geom2 come from touching/joined walls). Per direction (12 samples): rec fits fully (25 doubles, 0 unexplained) in all 4 directions; item fits 182/170/178/170 doubles with 39/17/37/17 unexplained (was 59-99 with 6 samples); hdr fits (5, 0). Window instance records still two lengths (571/573 B). files/openfit_geom3iso_2026.json. 2024 geom3 rosetta: base exists, variant/gt failed twice (Revit kill), requeued 220240.
- 2026-10-30 (c8-writer) isolated-wall item doubles still unexplained (17..39 per direction): 5 offsets (361, 613, 750, 828, 906) are the SAME value in each record (~ -2.5006 .. -2.5005, varying 1e-4 between walls, equal in pairs of samples, not linear in sx/sy/L/H: resid 6e-5), and the rest differ per direction (+x: 7017..8268 step 33/64 = a repeated block; +y/-y: 3260..8279). Extended products (sx*L, sx*H, squares, cross terms: EXTRA=1) do not reduce them. Next: check whether the writer can emit them as copied constants (Revit protocol) before spending more fitting effort; EXTRA/ISOLATED switches are in fit_open_geom3.py.
- 2026-10-30 (c8-writer) STAIR LENGTH (2026 rosetta stair_len: run (60,40)-(75,40) vs (87,40), tools/rosetta_delta.py): 3530 common elements; ~63 element/section rows change; the stair run element (303730) record GROWS from 125,544 to 224,949 bytes (+99 KB) for a 12 ft longer run (Revit adds treads/risers and their geometry), the hdr end-position doubles move linearly (74.80 -> 87.11 = +1.0253 per ft of run extension: x of the run end). A free-length stair therefore needs structural regeneration of the stair run record (per-step sections), not a linear fit; the existing shift object (fixed 15 ft run, free position) stays the supported stair. railing_len / curtain_len still to run.
- 2026-10-30 (c8-writer) LENGTH ROSETTAS (2026, tools/rosetta_delta.py): stair run +12 ft: run record 125,544 -> 224,949 B (treads added) = structural. Curtain wall +12 ft with fixed grid lines: 13 new elements (panels/mullions, only_var), several element records change size (583->448, 316->297, hdr 495->237 ...) = structural (a longer wall adds panels and mullions; free length needs regeneration of the panel/mullion set). Railing first segment +10 ft: same elements, SAME record sizes, 31 element sections change = candidate for a linear fit; railing_len2 (5/25 ft) queued for the 4-point linearity check. Conclusion: stairs and curtain walls stay fixed-shape shift objects; only railings may get a free length.
- 2026-10-30 (c8-writer) RAILING LENGTH is linear: 4 lengths (extra 0/5/10/25 ft on the first segment, rosettas railing_len + railing_len2, tools/fit_len.py): 97 doubles in the changed element records are exactly linear in length (1e-7), 3 are not (303734 rec@1125, 303735 rec@129, 303745 rec@310), no record changes size. A free-length railing is therefore a pure numeric rewrite of the cloned railing group. Next: dump the coefficients (files/railinglen_fit_2026.json), look at the 3 non-linear offsets, add spec key railings[].length, protocol 2026. 2024 needs the same rosettas (blocked by the Revit 2024 guest problem).
- 2026-10-30 (c8-writer) FREE-LENGTH RAILINGS VERIFIED in Revit 2026 (jobs/railinglen.cs on scenes/2026_writer_railings_len.rte): the 4 requested railings have path lengths 28 / 38 / 53 / 33 ft = base (20 + 8) + extra 0 / 10 / 25 / 5 and first segments 20 / 30 / 45 / 25 ft, start points at the requested offsets, exactly (Revit-reported curves). Together with the full protocol PASS (API audit off/on, UI, pick 0 misses) the spec key railings[].length is done for 2026. 2024 needs railing_len rosettas (blocked by the Revit 2024 guest open failure).
