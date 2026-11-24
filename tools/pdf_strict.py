"""strict ink/word comparison of two single-page PDFs (ours vs Revit): 150 dpi, 0.25 mm tolerance.
usage: pdf_strict.py OURS.pdf REVIT.pdf  ->  P R words_hit words_revit words_ours"""
import sys,pymupdf,numpy as np
from scipy.ndimage import binary_dilation
DPI=150; TOL=0.25
def mask(p):
    pm=p.get_pixmap(dpi=DPI,colorspace=pymupdf.csGRAY); return np.frombuffer(pm.samples,np.uint8).reshape(pm.h,pm.w)<200
def words(p): return [(w[4],(w[0]+w[2])/2,(w[1]+w[3])/2) for w in p.get_text("words")]
def visible(words,M):
    """words with ink under their box in mask M (150 dpi): Revit writes text that a viewport clips away into the PDF text layer
    (2022 rst_advanced S-2.1: three segments of graphical column schedule labels, one visible)"""
    k=DPI/72.0; out=[]
    for t,x,y in words:
        x0=int(max(0,(x-2)*k)); x1=int((x+2)*k)+1; y0=int(max(0,(y-2)*k)); y1=int((y+2)*k)+1
        if M[y0:y1,x0:x1].any(): out.append((t,x,y))
    return out
def meas(o,r,visible_only=False):
    a=pymupdf.open(o)[0]; b=pymupdf.open(r)[0]
    A=mask(a);B=mask(b);h=min(A.shape[0],B.shape[0]);w=min(A.shape[1],B.shape[1]);A=A[:h,:w];B=B[:h,:w]
    k=int(round(TOL/25.4*DPI)); st=np.ones((2*k+1,2*k+1),bool)
    P=(A&binary_dilation(B,st)).sum()/max(A.sum(),1); R=(B&binary_dilation(A,st)).sum()/max(B.sum(),1)
    wo=words(a);wr=words(b); used=set();hit=0
    if visible_only: wr=visible(wr,B); wo=visible(wo,A)
    for t,x,y in wr:
        for i,(t2,x2,y2) in enumerate(wo):
            if i not in used and t2==t and abs(x-x2)<2.8 and abs(y-y2)<2.8: used.add(i);hit+=1;break
    return round(P,3),round(R,3),hit,len(wr),len(wo),a.rect.width,a.rect.height,b.rect.width,b.rect.height
if __name__=="__main__": print(*meas(sys.argv[1],sys.argv[2]))
