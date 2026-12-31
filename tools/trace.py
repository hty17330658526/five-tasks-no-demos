"""Inspect development episodes via a read-only observer of the official solver."""
from pathlib import Path
import argparse,json,sys
from math import atan2, degrees, cos, sin
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import bench
from sim import eval as judge,env
import mujoco as mj

def observe(case, hook):
    start,step=judge.start,mj.mj_step
    agent=None
    def setup(*a):
        nonlocal agent
        m,d,agent=start(*a)
        return m,d,agent
    def capture(m,d):
        step(m,d)
        hook(m,d,agent)
    judge.start=setup
    mj.mj_step=capture
    try:
        return bench.evaluate(case)
    finally:
        judge.start=start
        mj.mj_step=step

def details(row,every):
    tag=None
    def hook(m,d,agent):
        nonlocal tag
        key=(agent.phase,agent.i)
        tick=round(d.time/.002)
        if tag==key and tick%every:
            return
        tag=key
        i=min(agent.i,len(agent.g)-1)
        obj=d.body('item'+str(i))
        x=obj.xpos
        R=obj.xmat.reshape(3,3)
        g=agent.g[i]
        angle=g[3] if len(g)==4 else 0
        a,b=cos(angle),sin(angle)
        to_local=np.array([[a,b,0],[-b,a,0],[0,0,1]])
        error=to_local@(x-g[:3])
        up=R[:,0]
        xy=degrees(atan2(R[1,0],R[0,0]))
        yaw=degrees(atan2(-R[0,1],R[1,1])-angle)
        pairs=set()
        for u,v in d.contact.geom:
            if m.geom_bodyid[u]>=19 or m.geom_bodyid[v]>=19:
                name=m.geom(u).name+'/'+m.geom(v).name
                if not 'table' in name:
                    pairs.add(name)
        print('%5d %10s %d'%(tick,tag[0],i), 'mm', np.round(x*1000,2),
              'err',np.round(error*1000,2),'up%.4f rot%6.2f yaw%6.2f gap %.2f'%(up[2],xy,yaw,d.qpos[6]*1000),
              ','.join(sorted(pairs))[:112])
    return observe((row['task'],row['mm'],row['seed']),hook)

def select(batch,task,mm,condition,idx):
    d=Path('experiments')/batch
    assert json.loads((d/'plan.json').read_text())['stage']=='train'
    records=[json.loads(x) for x in (d/'records.jsonl').read_text().splitlines()]
    choices=[r for r in records if r['task']==env.TASKS[task] and r['mm']==mm and
             (condition=='all' or (condition=='ok' and r['passed']) or condition in r.get('reason',''))]
    return choices[idx]

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('batch')
    p.add_argument('task',type=int)
    p.add_argument('--mm',type=float,default=0)
    p.add_argument('--only',default='all')
    p.add_argument('--idx',type=int,default=0)
    p.add_argument('--every',type=int,default=100)
    a=p.parse_args()
    row=select(a.batch,a.task,a.mm,a.only,a.idx)
    print('previous',row)
    print('observed',details(row,a.every))
