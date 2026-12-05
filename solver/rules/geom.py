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
