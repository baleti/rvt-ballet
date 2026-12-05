"""shade_fit.py REVIT.pdf OURS_FLAT.pdf OURS_CAMNORMAL.pdf [--bins N] [--json OUT]
Per-pixel data for fitting Revit's 3D shading (no images to look at). OURS_FLAT is the sheet rendered with RVT_SHADE_DEBUG=flat (unlit base
colour), OURS_CAMNORMAL with RVT_SHADE_DEBUG=camnormal (camera-space unit normal, r / u / toward-eye, as colour); both register with Revit's page.
Keeps pixels whose 3x3 neighbourhood has one normal and one base colour (no edges / linework) and whose normal decodes to unit length.
Prints, per normal bin (dominant axis and sign), pixel count, mean base grey, mean Revit grey and the ratio Revit / base, and the fraction
of base distance-from-white kept (255 - revit) / (255 - base)."""
import sys, json
import numpy as np
import pymupdf

DPI = 150


def raster(p):
    pm = pymupdf.open(p)[0].get_pixmap(dpi=DPI, colorspace=pymupdf.csRGB, alpha=False)
    return np.frombuffer(pm.samples, np.uint8).reshape(pm.h, pm.w, 3).astype(np.int32)


def samples(ref, flat, camn):
    R, F, N = raster(ref), raster(flat), raster(camn)
    h = min(a.shape[0] for a in (R, F, N)); w = min(a.shape[1] for a in (R, F, N))
    R, F, N = R[:h, :w], F[:h, :w], N[:h, :w]
    ok = np.ones((h, w), bool)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dy == dx == 0: continue
            ok &= (np.abs(np.roll(N, (dy, dx), (0, 1)) - N).max(2) <= 2) & (np.abs(np.roll(F, (dy, dx), (0, 1)) - F).max(2) <= 2)
    n = N / 127.5 - 1.0
    ok &= np.abs(np.linalg.norm(n, axis=2) - 1) < 0.04
    return R[ok], F[ok], n[ok]


def main(a):
    ref, flat, camn = a[:3]
    R, F, n = samples(ref, flat, camn)
    rg, fg = R.mean(1), F.mean(1)
    print(f'{len(rg)} px')
    out = []
    ax = np.abs(n).argmax(1); sg = np.sign(n[np.arange(len(n)), ax])
    for k in range(3):
        for s in (-1, 1):
            m = (ax == k) & (sg == s)
            if m.sum() < 200: continue
            # sub-bins by base grey
            for lo, hi in ((0, 120), (120, 180), (180, 256)):
                mm = m & (fg >= lo) & (fg < hi)
                if mm.sum() < 200: continue
                row = dict(axis='ruz'[k], sign=int(s), base_lo=lo, px=int(mm.sum()), n=[round(float(x), 3) for x in n[mm].mean(0)],
                           base=round(float(fg[mm].mean()), 1), revit=round(float(rg[mm].mean()), 1),
                           ratio=round(float(rg[mm].mean() / max(fg[mm].mean(), 1)), 3),
                           keep=round(float((255 - rg[mm]).mean() / max((255 - fg[mm]).mean(), 1)), 3))
                out.append(row); print(row)
    if '--json' in a:
        np.savez_compressed(a[a.index('--json') + 1], R=R.astype(np.uint8), F=F.astype(np.uint8), n=n.astype(np.float32))


if __name__ == '__main__':
    main(sys.argv[1:])
