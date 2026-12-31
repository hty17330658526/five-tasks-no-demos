"""Regenerate the first validation trials at +5mm, using the actual scored MuJoCo transforms."""
from pathlib import Path
from base64 import b64encode
import json, sys, math
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import verify, bench
from tools.trace import observe

def animated(row, angles=None):
    poses=[]
    phases=[]
    shapes=[]
    tick=0
    def frame(m,d,agent):
        nonlocal tick
        if angles is not None:
            angles.append(round(math.degrees(float(d.qpos[-1]-m.qpos0[-1])),6))
        if not shapes:
            for i in range(m.ngeom):
                g=m.geom(i)
                shapes.append([g.name,int(m.geom_bodyid[i]),int(m.geom_type[i]),
                               g.size.round(8).tolist(),g.pos.round(8).tolist(),g.quat.round(8).tolist()])
        now=[agent.phase,agent.i]
        if not phases or now!=phases[-1][1:]:
            phases.append([tick*2]+now)
        if tick%16==0:
            poses.append(np.concatenate((d.xpos*10000,d.xquat*32767),axis=1))
        tick+=1
    result=observe((row['task'],row['mm'],row['seed']),frame)
    if result!=row:
        raise RuntimeError(f'Non-reproducible trial: {row} vs {result}')
    a=np.rint(np.array(poses))
    assert np.isfinite(a).all() and abs(a).max()<=32767
    enc=b64encode(a.astype('<i2').tobytes()).decode()
    xml,mounts,goals=bench.SCENE(row['task'],row['seed'])
    print(row['task'],row['seed'],len(poses),'frames',row['passed'],row.get('push_target',''))
    return dict(record=row,step_ms=32,geoms=shapes,nbody=a.shape[1],frames=a.shape[0],
                raw=enc,events=phases,goals=goals,mounts=mounts)
if __name__=='__main__':
    plan,meta,groups=verify.check_folder(bench.ROOT/'experiments/gate')
    assert meta==bench.snapshot()
    data=[]
    for task in bench.TASKS:
        rows=groups[task+' 5mm']
        if task=='jepa_perturb':
            for target in ['active','placed']:
                data.append(animated(next(r for r in rows if r.get('push_target')==target)))
        else:
            data.append(animated(rows[0]))
    path=bench.ROOT/'report/validation.json'
    path.write_text(json.dumps(dict(policy=meta['files']['sim/policy.py'],clips=data),separators=(',',':')))
    print(path,path.stat().st_size)
