"""SubsetFile: drop-in for reader.File that loads ONLY the record classes the sheet/view decoder asks for (rvt-ballet fastquery, parallel, cold, ~seconds on a 1 GB file)
instead of every record of the model (the reader needs ~60 MB RAM per MB of file). Graphics (saved channel 103) stay lazy through File.g."""
import os, sys
from .reader import File, INVALID

_FQ = [p for p in os.environ.get("RVT_FQ_PATHS", "~/rvt-fq:~/rvt-ballet-big/core:~/rvt-ballet-big/vendor").split(":")]; _FQ = [os.path.expanduser(p) for p in _FQ]
SHEET_CLASSES = ("PenWidthTableElem LinePatternElem FillPatternElem CategoryElem GStyleElem FontElem TextNoteAttributes TagNoteAttributes ProjectPhase AllProjectPhases "
                 "PhaseFilterElem ParameterFilterElement SelectionFilterElement Viewer Viewer3d ModelClipBox DBViewType DBViewTypeAreaPlan ViewportAttributes Viewport GCSViewport "
                 "ScheduleInstance FamilyInstance FamilySymbol ViewSheetSet").split()


# classes a view draw reads beyond the sheet metadata (model elements, annotations, view-owned elements); found by comparing SubsetFile draws with the stock reader on
# the Snowdon 2025 sample (view-shown classes missing from the first list: dimensions, spot elevations, shaft openings, arc walls, ...)
MODEL_CLASSES = ("SWall ArcWall Floor Ceiling CeilingAndFloor Roof RoofBase RoofSoffit RoomElem Level Grid TextNote StairsElement StairsRun StairsPathElement Railing CurveElem "
                 "FilledRegion IndependentTag RoomTag KeynoteTag Section Callout InteriorElev InteriorElevArrow RefPlane Mullion CurtainGrid ImageInstance Opening ShaftOpening "
                 "ExtentElem CeilingGrid LinearDimString AngularDim RadialDim SpotElevation SpotSlope SpotCoordinate SpanDirectionSymbol BasePoint CoordinateSystemDisplayElem "
                 "ElementGroup ContFooting JoistSystem BeamSystemTag ModelClipBox CompoundCeilingType FloorAttributes BasicWallType NewCurtainWallType CurtainWallType NRCurtainWallType PathOfTravel MaterialElem AppearanceAssetElem DesignOption DesignOptionSet").split()

OWNED = ("FamilyInstance", "Viewport", "GCSViewport", "ScheduleInstance", "Viewer3d") + tuple(MODEL_CLASSES)      # classes whose ElementHeader (category, owner view, view flags) is fetched


class SubsetFile(File):
    def __init__(self, fn, classes=SHEET_CLASSES, prefixes=("DBView",), suffixes=("Attributes",), log=None):
        for p in _FQ:
            if os.path.isdir(p) and p not in sys.path: sys.path.insert(0, p)
        os.environ.setdefault("RVT_NO_CAP", "1")
        from rvtballet import fastquery as FQ, fastinfo as FI
        FI._reduce = lambda c, rec: {"id": rec["id"], "fields": rec["fields"]}          # whole records (the stock reducer keeps a few fields per class; forked workers inherit this)
        self.fn = os.path.abspath(fn); self._g = None
        want = set(classes)
        recs, hdr, G = FQ.classes(self.fn, lambda c: c in want or any(c.startswith(p) for p in prefixes) or any(c.endswith(q) for q in suffixes),      # *Attributes: grid / level / text / line-style attribute records
                                  header_ids=lambda r: [e for (e, c) in r if c in OWNED], log=log)
        self.W = G.get("W"); self.idbits = 64 if (self.W or 4) == 8 else 32
        self.classes = []
        self.byid = {}; self.bycls = {}
        for (eid, c), r in recs.items():
            r = dict(r); r["class"] = c; r.setdefault("id", eid)
            self.byid.setdefault(eid, []).append(r); self.bycls.setdefault(c, []).append(r)
        for c in OWNED:
            for r in self.bycls.get(c, []):
                h = hdr.get(r["id"])
                if h and h[1] is not None: r["fields"]["m_ownerDBViewId"] = h[1]
        self.eh = {e: {"m_categroryId": h[0], "m_categoryId": h[0], "m_ownerViewId": h[1], "m_ownerDBViewId": h[1], "m_viewRules": {"m_nVisibleViewFlags": (h[4] if len(h) > 4 else None)}} for e, h in hdr.items() if h}       # ElementInfo reads the reader's misspelt m_categroryId / m_ownerViewId
        self.G = G

    def tagname(self, tag):
        """class name of a record tag (File.classes[tag - 12]; fastquery's G['cnames'] is keyed by the same tag)"""
        try: return self.G['cnames'].get(int(tag))
        except Exception: return None
