"""ink_overlay.py OURS.pdf REVIT.pdf OUT.png [DPI] [x0 y0 x1 y1 in pt]: black = both, red = Revit ink only, blue = ours only (0.25 mm tolerance)."""
import sys, numpy as np, pymupdf
from scipy.ndimage import binary_dilation
from PIL import Image
dpi = int(sys.argv[4]) if len(sys.argv) > 4 else 75
clip = pymupdf.Rect(*map(float, sys.argv[5:9])) if len(sys.argv) > 8 else None
def m(f):
    pm = pymupdf.open(f)[0].get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, clip=clip); return np.frombuffer(pm.samples, np.uint8).reshape(pm.h, pm.w) < 200
A = m(sys.argv[1]); B = m(sys.argv[2]); h = min(A.shape[0], B.shape[0]); w = min(A.shape[1], B.shape[1]); A = A[:h, :w]; B = B[:h, :w]
k = max(1, int(round(0.25 / 25.4 * dpi))); st = np.ones((2 * k + 1, 2 * k + 1), bool); Ad = binary_dilation(A, st); Bd = binary_dilation(B, st)
img = np.full((h, w, 3), 255, np.uint8); img[A & Bd] = (0, 0, 0); img[B & ~Ad] = (230, 0, 0); img[A & ~Bd] = (0, 90, 255)
Image.fromarray(img).save(sys.argv[3]); print('both', int((A & Bd).sum()), 'revit-only', int((B & ~Ad).sum()), 'ours-only', int((A & ~Bd).sum()))
