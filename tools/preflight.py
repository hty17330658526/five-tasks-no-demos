"""Check what the controller can see and what the shift wrapper changes."""
import ast, math, sys
from pathlib import Path
from xml.etree import ElementTree as ET
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import bench
from sim import env, policy

def inspect_source():
    data=bench.SOURCE.read_bytes()
    assert len(data)<5001 and data.isascii()
    tree=ast.parse(data)
    names=[]
    for elt in ast.walk(tree):
        if isinstance(elt,ast.ImportFrom):names.append(elt.module)
        if isinstance(elt,ast.Import):names.extend(x.name for x in elt.names)
        if isinstance(elt,ast.Name):
            assert elt.id not in ('seed','trial','open','globals','eval','exec','__import__','compile','getattr')
        if isinstance(elt,ast.Attribute):
            assert elt.attr not in ('random','load','save','fromfile','tofile','ctypes','base')
            assert not elt.attr.startswith('__')
    assert sorted(names)==['cmath','math','numpy']
    print('Policy source:',len(data),'bytes, imports',names)

def inspect_shift():
    path=bench.ROOT/'experiments/scout/plan.json'
    import json
    jobs=json.loads(path.read_text())['jobs']
    bench.EXTRA=5
    changes=[]
    for task in bench.TASKS:
        sample=[s for t,mm,s in jobs if t==task and mm==5][:8]
        assert len(sample)==8
        for seed in sample:
            a,b,g=bench.SCENE(task,seed,'JEPA')
            x,y,z=bench.shifted_scene(task,seed,'JEPA')
            assert b==y and g==z
            orig, moved=ET.fromstring(a),ET.fromstring(x)
            for i in range(len(g)):
                k=f"./worldbody/body[@name='item{i}']"
                p,q=orig.find(k),moved.find(k)
                disp=np.fromstring(q.get('pos'),sep=' ')-np.fromstring(p.get('pos'),sep=' ')
                assert abs(np.linalg.norm(disp)-.005)<1e-12 and disp[2]==0
                changes.append(disp[:2])
                q.set('pos',p.get('pos'))
            assert ET.tostring(orig)==ET.tostring(moved)
    assert len(np.unique(np.round(changes,10),axis=0))==len(changes)
    print('Shifted bodies:',len(changes),'all 5 mm, Z unchanged; all other XML, goals and mounts unchanged')

def inspect_ik():
    distances=[]
    import mujoco as mj
    for task in bench.TASKS:
        xml, mounts, goals = env.scene(task, (1<<52)+19)
        m=mj.MjModel.from_xml_string(xml)
        d=mj.MjData(m)
        for i,g in enumerate(goals):
            j=0 if g[0]<0 or task=='airpods_insert' else 1
            for tip in ([0] if task.startswith('jepa') else [.2186]):
                c=complex(*g[:2])
                z=.034 if not tip else g[2]
                q=policy.arm(mounts[j],c,z,0,tip)
                d.qpos[8*j:8*j+6]=q
                mj.mj_forward(m,d)
                wrist=d.body('LR'[j]+'link6')
                point=wrist.xpos+(tip or .22603)*wrist.xmat.reshape(3,3)[:,2]-.091*wrist.xmat.reshape(3,3)[:,2]
                err=np.linalg.norm(point-[c.real,c.imag,z])
                distances.append(err)
    print('Largest model-space IK residual in mm:',max(distances)*1000)
    assert max(distances)<.0001

if __name__=='__main__':
    print(bench.snapshot()['files']['sim/policy.py'])
    inspect_source()
    inspect_shift()
    inspect_ik()
