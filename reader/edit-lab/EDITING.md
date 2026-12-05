# edit-lab: in-place editing of real .rvt projects (no Revit needed to produce the file)
Code: `rvtedit.py` (class `Edit`, CLI `python3 rvtedit.py SRC DST op op ...`), `rvtgen_e.py` (copy of write-lab rvtgen with HDR/ITEM skip), `oracle.py` (open in the offline Revit VM, C# readback, optional SaveAs `--keep`), `probe1.py`, `recwalk.py`/`difftpl.py`/`difflog.py` (analysis).
Always edit a COPY of the corpus file; run offline invariants with `write-lab/vcheck.py FILE --seed ORIG` (unedited Structural 2024 shows 3 baseline FAILs: only extra FAILs count).
Ops: `str:EID:OLD:NEW` string parameter value (size changing) | `rl:EID:OLD:NEW` rename level | `rv:EID:OLD:NEW` rename view/sheet | `fld:EID:Field:value:d` scalar field (DBView.m_scale) |
`dbl:EID:PID:value` stored double param (derived values are not honoured) | `mv:EID:dx:dy[:dz]` move FamilyInstance | `del:ID,ID..` delete elements (list dependents yourself) |
`cp:EID:dx:dy[:dz]` copy FamilyInstance translated | `vpo:EID:x:y` set Viewport.m_offset (sheet position) | `rot:EID:deg` rotate FamilyInstance (PASS 2024+2026: placement, bbox and cached solid rotated) | `aw:x0:y0:x1:y1:height:level:levelZ:wallType:phase:likeWall[:width]` new straight wall (env YEAR=2026 for 2026).
## Rules learnt
* Edits are queued (Gen.commit applies in descending offset order of the unedited file); never call Editor.set_string directly next to deletes/inserts.
* Gen.locate's zone heuristic matches 21-byte tag-0x100 byte patterns that are not records (Wall ids): drop them or the record chain breaks.
* Insert new header/record/zone item at index 1, not 0 (HDR_SKIP/REC_SKIP/ITEM_SKIP=1): index 0 => CorruptModelException in real projects. The three lists are parallel.
* Revit cascades a wall delete to hosted/tags/dimensions (7 more for wall 585255); delete them too (opens either way, Revit drops orphans only with audit).
* A new wall needs the thickness of its type: the fitted template is 200 mm; half-thickness terms (+-T2 coefficients, constants T2/2T2) are rescaled, result = Revit's regenerated solid (volume exact).
* Geometry-driving parameters (wall height, ...) are not stored in the parameter set only; changing the stored double has no effect.
* Pick check (write-lab pickwalls) is meaningless on corpus projects (0 hits on the original).
* Latest-registry append: only lists with >=2 ids (n==1 'lists' are per-element structures; HVAC 2024 became CorruptModel otherwise).
* VM is shared with other agents (rfacheck etc.): oracle runs wait on write-lab/campaign/vm.lock.
* cp: instances that own dependent children (header regenOnly/deletion lists naming other elements, e.g. Facades 2024) corrupt the model; only childless instances can be copied.
regress.sh = one-command rerun of the combined Structural test (2024+2026).
- memory: from now on run rvtedit via ./h1edit.sh YEAR SRC DST ops (remote-host); remote-host only for oracle.py (light).
* MULTI-PARTITION files (Electrical 2026: 4, Site: 2): a new element (cp, aw) must be inserted into the LAST partition (verified: Electrical 2026 copy invisible in partition 39, found in 41; Site 2024 ok in its last). The CLI picks the last partition automatically for cp/aw and reads the template from the element's own partition (Edit._tgen). Edits of existing elements (mv/del/str...) must be in the partition that is edited in the save (PART env): _chk raises otherwise; do them in a separate save.
* several edits of one record are merged (Edit._rec_edit); move/rotate use replace_existing and must not be combined with other edits of the same element in one save.
* 'deps:EID' lists the elements whose header deletion list names EID (27 for the Structural wall 585255 incl. sketch curves and neighbouring walls). Revit's real cascade for that wall was only 7 (FamilyInstance x2, IndependentTag x2, LinearDimString x2 + Alignment): do NOT delete the whole list; choose by class (hosted instances, tags, dimension strings, constraints).
New ops (2026-10-21): `as:SHEETID:NUMBER:NAME` empty sheet cloned from an existing sheet's 6-element group (ids consecutive from SHEETID) | `av:VIEWID:NAME` plan view cloned with its structural group (source not on a sheet; its annotations are not cloned) | `pv:TPL_VP:VIEW|@:SHEET|@[:x:y]` place a view on a sheet (TPL_VP = a placed viewport of the project; @ = the view/sheet created earlier in this run). Project/type parameters use `str`/`dbl` (records spanning gzip members are patched in place by rvtedit._modify_span).
- vtpl:VIEW:TPLID|-1 assign/clear view template; view/sheet ops auto-pick the partition of the edited view/sheet (multi-partition ok if all involved elements share it)
- vds:VIEW:style (wire/hlr/shaded/shadededges/rendering), int:EID:PID:VAL (e.g. -1011002 detail level)
- ovr:VIEW:IDS:R:G:B | ovr:VIEW:IDS:ht  per-element override in a view 
- ovx:VIEW:IDS:color=RRGGBB,ht=1,lw=7,tr=50 (supersedes ovr; appends to existing element overrides)
- ovx also takes fp=PATTERNID,fc=RRGGBB (surface foreground fill pattern + colour)
- hosted add (cp of a window/door on its host): instance + host link valid in Revit; the host wall's opening is cut by Revit on the first regeneration of the window (verified: move window -> wall volume 10.2257 -> 10.1747); file as saved shows the uncut wall
- ovx cut keys: clw=N, cc=RRGGBB, cfp=PATTERNID, cfc=RRGGBB
