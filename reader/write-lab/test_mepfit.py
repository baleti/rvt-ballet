#!/usr/bin/env python3
"""test_mepfit.py YEAR LOG ROS SEL SUF : regenerate samples SEL of rosetta <year>_<ROS>_base from the first selected sample + files/mepfit_<year><SUF>.json; print per role the count of differing bytes outside the first 16 and the offsets differing in all samples"""
import sys,os,re,json,math,struct; sys.path.insert(0,os.path.expanduser('~/rvt-research/write-lab'))
os.environ['ROS']=sys.argv[3]
import rvtgen, rosetta_features as RF
Y=int(sys.argv[1]); log=open('pipeline/logs/'+sys.argv[2]).read(); NAME=sys.argv[3]; SEL=[int(x) for x in sys.argv[4].split(',')]; SUF=sys.argv[5]
B=[tuple(float(v) for v in m.split(',')) for m in re.findall(r'new double\[\]\{([^}]*)\}',RF.F[NAME][1])]
line=[l for l in log.splitlines() if l.startswith(NAME+' base created')][0]
Ds=[int(m) for m in re.findall(r' D\d+=(\d+)',line)]
g=rvtgen.Gen(os.path.expanduser('~/rvt-research/rosetta/%d_%s_base.rte'%(Y,NAME)))
fit=json.load(open('files/mepfit_%d%s.json'%(Y,SUF)))
def feats(x,y,dx,ddy):
    L=math.hypot(dx,ddy); e={'1':1.0,'L':L,'ux':dx/L,'uy':ddy/L,'aux':abs(dx)/L,'auy':abs(ddy)/L,'ang':math.atan2(ddy,dx),'uxuy':dx*ddy/L/L,'ux2':dx*dx/L/L,'uy2':ddy*ddy/L/L,'tan':ddy/dx if dx else 0,'cot':dx/ddy if ddy else 0,'iL':1/L,'hL':L/2,'adx':abs(dx),'ady':abs(ddy),'dx':dx,'dy':ddy}
    for nm,oy in (('d',0),('p',5)):
        X0,Y0,X1,Y1=x,y+oy,x+dx,y+oy+ddy
        e.update({nm+'x0':X0,nm+'y0':Y0,nm+'x1':X1,nm+'y1':Y1,nm+'xmin':min(X0,X1),nm+'xmax':max(X0,X1),nm+'ymin':min(Y0,Y1),nm+'ymax':max(Y0,Y1),nm+'mx':(X0+X1)/2,nm+'my':(Y0+Y1)/2})
    return e
for r in range(5):
    f0=fit[str(r)]; T=[g.template(Ds[s]+r) for s in SEL]; bad={}
    for i,s in enumerate(SEL):
        F=feats(*B[s]); 
        for key in ('rec','hdr','item'):
            if not isinstance(f0.get(key),dict) or 'found' not in f0[key] or len(T[i][key])!=len(T[0][key]): continue
            b=bytearray(T[0][key])
            for off,(fn,co) in f0[key]['found'].items(): struct.pack_into('<d',b,int(off),sum(c*F[n] for n,c in zip(fn,co)))
            for o in range(16,len(b)):
                if o%8==0 and o+8<=len(b):
                    x=struct.unpack_from('<d',b,o)[0]; y=struct.unpack_from('<d',T[i][key],o)[0]
                    if not (x==y or abs(x-y)<=1e-6*max(1,abs(y))) and not (x!=x and y!=y): bad.setdefault((key,o),set()).add(i)
    print(r,f0['cls'],'diff double slots:',{k:(len(v),) for k,v in list(bad.items())[:6]},'total',len(bad))
if os.environ.get('DUMP'):
    r=0; f0=fit['0']; T=[g.template(Ds[s]) for s in SEL]
    for i,s in enumerate(SEL[1:3],1):
        F=feats(*B[s]); b=bytearray(T[0]['item'])
        for off,(fn,co) in f0['item']['found'].items(): struct.pack_into('<d',b,int(off),sum(c*F[n] for n,c in zip(fn,co)))
        n=0
        for o in range(16,len(b)-7,8):
            x=struct.unpack_from('<d',b,o)[0]; y=struct.unpack_from('<d',T[i]['item'],o)[0]
            if x==x and y==y and not(x==y or abs(x-y)<=1e-6*max(1,abs(y))) and n<8: print('s',s,o,x,y,'fit' if str(o) in f0['item']['found'] else 'nofit'); n+=1
