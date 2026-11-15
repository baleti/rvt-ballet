"""SubsetFile draws must equal the stock reader's draws (the subset loader is the only way to draw a ~1 GB model; on the Snowdon sample the first version dropped annotations, dimensions, grid heads and text).
Needs an Autodesk sample (RVT_SUBSET_SAMPLE=/path/Snowdon.rvt) and rvt-fq's fastquery with the 5th header item; skipped otherwise. Compares prim counts and layer signatures of the first 6 plan views."""
import os, hashlib, pytest
SAMPLE = os.environ.get("RVT_SUBSET_SAMPLE")
pytestmark = pytest.mark.skipif(not SAMPLE or not os.path.exists(SAMPLE or ""), reason="set RVT_SUBSET_SAMPLE to an Autodesk sample")


def _draws(subset):
    from rvtsheets.reader import names
    from rvtsheets.decode import Decoder
    from rvtsheets.viewdraw import ViewDrawer
    if subset:
        import rvt_xcache
        import rvtsheets.subset as SS
        f = SS.SubsetFile(SAMPLE, classes=list(SS.SHEET_CLASSES) + list(SS.MODEL_CLASSES))
        sub = {"recs": {(r["id"], c): r for c, rs in f.bycls.items() for r in rs}, "eh": f.eh, "W": f.W}
        rvt_xcache.get_x = lambda p: sub; rvt_xcache.get_x_ro = lambda p: sub
        f.g._cen = {"cls": {r["id"]: c for c, rs in f.bycls.items() for r in rs}, "ws": {}}
        d = Decoder.__new__(Decoder); d.f = f; d.cat_names = names("category"); d.param_names = names("param")
    else:
        d = Decoder(SAMPLE)
    doc = d.doc(); dr = ViewDrawer(d, doc); out = {}
    for v in [v for v in doc["views"].values() if v.get("kind") == "plan"][:6]:
        pr = dr.draw(v["id"])["prims"]
        out[v["id"]] = (len(pr), hashlib.sha1(repr([(p["t"], p.get("layer")) for p in pr]).encode()).hexdigest())
    return out


def test_subset_equals_stock():
    import subprocess, sys, json
    # separate processes: the subset run patches rvt_xcache for the whole process
    code = "import json,sys; sys.path.insert(0,%r); import test_subset_equiv as T; print('J'+json.dumps({str(k):v for k,v in T._draws(%s).items()}))"
    here = os.path.dirname(os.path.abspath(__file__))
    r = [json.loads([l for l in subprocess.run([sys.executable, "-c", code % (here, s)], capture_output=True, text=True, env=os.environ).stdout.splitlines() if l.startswith("J")][0][1:]) for s in (False, True)]
    assert r[0] == r[1]
