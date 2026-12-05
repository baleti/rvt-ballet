# solver: element-level model of a .rvt and Revit-style edits

Goal: stop patching bytes per case. An edit is planned as Revit performs it: the primary field change, then every
derived field Revit recomputes (regeneration), then re-encoding of all derived storage. The planner returns the COMPLETE
change-set or a REFUSAL naming the derived field it does not understand. It never guesses.

## Shared interface (all lanes; extend, never rewrite another lane's module)

- `solver.model`   `Model(path)`: lazy decoded elements. `m.elem(eid)` -> `Elem(eid, cls, fields, part, off)`;
                   `flatten(fields)` -> `{path: value}` with paths like `m_taggedEntitiesCell.m_taggedEntities[0].obj.m_taggedId`.
- `solver.witness` `diff_elems(model_a, model_b, eids)` -> `{eid: [(path, a, b)]}` (decoded-tree diff, not byte offsets);
                   CLI: `python3 -m solver.witness A.rvt B.rvt EID...` (or `--from-json BASE_AFTER.json`).
- `solver.rules`   `Rule` (id, lane, edit_class, derives: list of field-path patterns, formula callable or None,
                   level 1..4, status PROPOSED|PROVEN|FAILED|REFUSE, evidence: list of witness ids and results).
                   `REGISTRY` filled by lane modules in `solver/rules/<lane>.py`, each registering its own rules.
- `solver.planner` `plan(model, intent)` -> `ChangeSet(primary, derived, refusals)`; intent is a dict like
                   `{'op': 'change_type', 'eid': 671837, 'type': 677653}`. A ChangeSet with any refusal is not writable.
- `solver/evidence/*.jsonl` one line per witness experiment: {rule, base, year, edit, predicted, actual, held_out, result}.

Levels (Daniel 2026-12-05), record which one a rule uses:
1 witness-fit closed formula; 2 regeneration emulation on the element graph; 3 Revit-in-the-loop (VM computes the
derived records for exactly this edit, solver lifts ONLY those, strict judge verifies); 4 learned table/generator
validated by held-out witnesses.

PROVEN = reproduces Revit's own fields on >=2 bases and >=2 Revit years, and a held-out witness was predicted before
looking. FAILED predictions are kept in evidence.

Data rule: only Autodesk samples and synthetic files; client/office files never appear in evidence (ids f01..f50 only).

## Lanes
- types (c7x-opussolvertypes): change_type, duplicate type, type params, families/symbol regeneration, Save As year upgrade.
- core (c3x-opussolvercore): `solver.container` (`Container(path)`: streams, inflated Global/*, ElemTable rows `Row(id,a,f1,f2,raw)`,
  save layers = Partitions/N bottom first, Adler-valid records `Rec(layer,off,length,tag,raw)` per id, ElementHeaders, episode->layer map);
  `solver.compare` (container-level diff of two saves, CLI `python3 -m solver.compare A B`); `solver.rules.__init__` (Rule, REGISTRY,
  register, load_all, record); `solver.planner` (plan/ChangeSet/Refusal); `solver/rules/core.py` (save-episode bookkeeping and layer
  rules: ElemTable triples, History, DIT, BasicFileInfo, Contents, partition naming / new layer N+1 / Save As merge, frames).
  Witness scorer: `python3 -m solver.score_core` (every rule in rules/core.py against the Revit-made pairs in ~/c2x-diff).
- geom (c5x-opussolvergeom): `solver.spatial` (`Spatial(path)`: last-phase LevelRoomPlan topologies, `predict_membership(eid, point)` -> (room, space) or `Refusal`), `solver.spatial_learn` (move field-rule learner over Revit twins), `solver/rules/geom.py` (G0 move field table, G1 room/space membership, G1B header deletion parents); evidence in `evidence/geom.jsonl`.
