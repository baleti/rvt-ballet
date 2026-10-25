#!/usr/bin/env python3
"""fit_mep.py YEAR LOGNAME : fit the records (roles = id - first id of each duct/pipe, stride 5) of rosetta <year>_mep12_base -> files/mepfit_<year>.json {duct|pipe: {role: {rec/hdr/item: fit}}}"""
import sys,os,re,json,math; sys.path.insert(0,os.path.expanduser('~/rvt-research/write-lab'))
import rvtgen,fitgen
Y=int(sys.argv[1]); log=open(os.path.expanduser('~/rvt-research/write-lab/pipeline/logs/'+sys.argv[2])).read()
NAME=os.environ.get('ROS','mep12')
B12=[(0,300,4,0),(0,310,7.5,0),(0,320,12,0),(0,330,20,0),(0,340,33,0),(0,350,60,0),(100,300,-15,0),(100,310,0,15),(100,330,0,-22),(100,360,9,12),(120,360,-18,24),(140,300,0,40)]
BD=[(70,400,-4,0),(70,410,-7.5,0),(70,420,-12,0),(70,430,-20,0),(70,440,-33,0),(70,450,-60,0),(200,400,0,4),(210,400,0,7.5),(220,400,0,12),(230,400,0,20),(240,400,0,33),(250,400,0,60),(300,470,0,-4),(310,470,0,-7.5),(320,470,0,-12),(330,470,0,-20),(340,470,0,-33),(350,470,0,-60)]
import rosetta_features as RF
B=[tuple(float(v) for v in m.split(',')) for m in re.findall(r'new double\[\]\{([^}]*)\}',RF.F[NAME][1])]
line=[l for l in log.splitlines() if l.startswith(NAME+' base created')][0]
g=rvtgen.Gen(os.path.expanduser('~/rvt-research/rosetta/%d_%s_base.rte'%(Y,NAME))); out={}
Ds=[int(m) for m in re.findall(r' D\d+=(\d+)',line)]; Ps=[int(m) for m in re.findall(r' P\d+=(\d+)',line)]
assert all(p==d+2 for d,p in zip(Ds,Ps)) and all(Ds[k+1]-Ds[k]==5 for k in range(len(Ds)-1))
feats=[]
for x,y,dx,ddy in B:
    L=math.hypot(dx,ddy); e=dict({'1':1.0,'L':L,'ux':dx/L,'uy':ddy/L,'aux':abs(dx)/L,'auy':abs(ddy)/L,'ang':math.atan2(ddy,dx),'uxuy':dx*ddy/L/L,'ux2':dx*dx/L/L,'uy2':ddy*ddy/L/L,'tan':ddy/dx if dx else 0,'cot':dx/ddy if ddy else 0,'iL':1/L,'hL':L/2,'adx':abs(dx),'ady':abs(ddy),'dx':dx,'dy':ddy})
    for nm,(oy,z) in (('d',(0,9)),('p',(5,8))):
        X0,Y0,X1,Y1=x,y+oy,x+dx,y+oy+ddy
        e.update({nm+'x0':X0,nm+'y0':Y0,nm+'x1':X1,nm+'y1':Y1,nm+'xmin':min(X0,X1),nm+'xmax':max(X0,X1),nm+'ymin':min(Y0,Y1),nm+'ymax':max(Y0,Y1),nm+'mx':(X0+X1)/2,nm+'my':(Y0+Y1)/2})
    feats.append(e)
SEL=[int(x) for x in os.environ.get('SEL',','.join(map(str,range(len(B))))).split(',')]; feats=[feats[k] for k in SEL]; Ds=[Ds[k] for k in SEL]; SUF=os.environ.get('SUF','')
for r in range(5):
    Ts=[g.template(d+r) for d in Ds]; role={'cls':Ts[0]['cls']}
    for key in ('rec','hdr','item'):
        if len({len(t[key]) for t in Ts})!=1: role[key]={'lens':[len(t[key]) for t in Ts]}; continue
        role[key]=fitgen.fit_samples([t[key] for t in Ts],feats,maxterms=3)
    out[r]=role
    print(r,role['cls'],{k:(len(role[k]['found']),role[k]['unexpl']) if role[k] and 'found' in role[k] else role[k] for k in ('rec','hdr','item')},flush=True)
json.dump(out,open(os.path.expanduser('~/rvt-research/write-lab/files/mepfit_%d%s.json'%(Y,SUF)),'w'),default=str)
