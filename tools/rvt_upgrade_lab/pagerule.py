"""Revit's last ECC page size for a Global stream (c5x-opusupgrade 2026-11-29, offline fit 143/143 Global last pages of 24 Autodesk corpus files 2020-2023).
Needed data bits = 8*r + 6 (r = payload bytes in the last page up to the gzip member end). For every allowed parity width d:
codewords u = ceil(bits/(2^d-1-d)); if u > 65: u rounded up to odd, L = 2^d-1; else u = 65 and L = the shortest length that holds the bits.
Revit takes the (d,u) with the least parity bits d*u; N = ceil(u*L/8)."""
import ecc
def revit_last_page(r, X=6):
    bits = 8 * r + X; best = None
    for d in sorted(ecc.ALLOWED):
        Lmax = (1 << d) - 1
        u = -(-bits // (Lmax - d))
        if u > 65:
            if u % 2 == 0: u += 1
            L = Lmax
        else:
            u = 65; L = d + 1
            while u * (L - d) < bits: L += 1
            if L > Lmax: continue
        if u > 255: continue
        N = -(-u * L // 8)
        if ecc.params(N) != (d, u, L) or ecc.data_capacity(N) < r: continue
        if best is None or d * u < best[0]: best = (d * u, N)
    if best is None: raise ValueError('no Revit page for %d bytes' % r)
    return best[1]
