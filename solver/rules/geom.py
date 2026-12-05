"""Geometry / spatial lane rules (c5x-opussolvergeom): move / rotate / resize / delete derived fields. Implementation: solver/spatial.py."""
from . import Rule, register

register(Rule('G1-ROOM-MEMBERSHIP', 'geom', 'move', ['FamilyInstance.m_pDesignPropManager.m_idRoom', 'FamilyInstance.m_pDesignPropManager.m_idSpace'], 2,
              'PROPOSED', evidence=['evidence/geom.jsonl#c7firm20', 'evidence/geom.jsonl#corpus_g1'],
              note='regen emulation on the stored plan topology: m_idRoom = room whose seed (RoomElem.m_point) is in the same last-phase '
                   'LevelRoomPlan circuit as the instance origin; refuse on thickness band / undecoded circuit / missing phase. '
                   'Category-dependent: furniture stores no room (2020 Residential), doors use From/To (not this rule)'))
register(Rule('G1B-DELETION-PARENT', 'geom', 'move', ['header ElementParents.m_deletion (room id entry, ids sorted ascending)'], 1, 'PROPOSED',
              evidence=['evidence/geom.jsonl#c7firm20'],
              note='c7firm20: header deletion list [level, phase, symbol, self, room] rewrites room 159931 -> 159925 with m_idRoom; '
                   'room -> none / none -> room changes the header length (not yet witnessed)'))
register(Rule('G0-MOVE-FIELDS', 'geom', 'move', ['every decoded record/header/zone field of the moved element'], 4, 'PROPOSED',
              evidence=['evidence/geom.jsonl#learn_move'],
              note='learned table (class, part, field) -> same | translate | other from Revit move twins (solver/spatial_learn.py); '
                   'a field seen as other (or never seen) refuses'))
register(Rule('G2-SEG-AREA', 'geom', 'move', ['LevelRoomPlan.m_segments[].m_info.m_area', 'm_info.m_areaOnRight'], 1, 'PROPOSED',
              evidence=['evidence/geom.jsonl#g2_seg_area'],
              note='straight SWall segment p0->p1 (wall centreline piece), h = type width / 2: m_area = cross(p0,p1)/2 + h*L - h*h, '
                   'm_areaOnRight = cross(p0,p1)/2 - h*L + h*h: 1434/1435 straight SWall segments on 4 files 2017-2023 (solver/tools/geom_segfit.py); 1 open exception (2020 wall 169877, w 2.0, L 1.75: no real h fits). Curved segments and walls without a decoded type width not covered.'))
register(Rule('G2-CIRCUIT-AREA', 'geom', 'move', ['LevelRoomPlan.m_circuits[].m_area (room/space area)'], 1, 'PROPOSED',
              evidence=['evidence/geom.jsonl#g2_circuit_area'],
              note='positive circuit area = area of the polygon of its sides (centreline segments) each offset to its left by its wall half width, '
                   'consecutive offset lines intersected. Phase topologies: 196/196 decodable circuits on 5 Autodesk files 2017-2020 (solver/tools/geom_circfit.py); '
                   'AreaScheme topologies use other boundary rules (18+18+1 misses, not this rule). Non-wall bounding elements skipped (width not decoded).'))
register(Rule('G2-CIRCUIT-ENV', 'geom', 'move', ['LevelRoomPlan.m_circuits[].m_envelope.m_corners'], 1, 'PROPOSED',
              evidence=['evidence/geom.jsonl#g2_circuit_env'],
              note='circuit envelope = axis box of every stored point of its side segments (location lines, not faces); '
                   '525/525 circuits (2020 Residential, 2018 rac_advanced incl. 164 with curved sides, 2018 rme_basic): solver/tools/geom_envfit.py'))
register(Rule('G1C-SELF-BOUNDING', 'geom', 'move', ['FamInstDesignPropertyManager.m_idRoom/m_idSpace of a room-bounding instance'], 1, 'PROPOSED',
              evidence=['evidence/geom.jsonl#g1c'],
              note='an instance hosting segments of the plan topology (m_roomBounding 1) stores no room/space (514/514, 4 years); Revit move twin '
                   'g2w20col changed only the column record: LevelRoomPlan is a lazy cache, not regenerated on save.'))
