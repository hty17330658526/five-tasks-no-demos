"""Evaluate the standalone controller. No controller actions live in this driver."""
import argparse, collections, hashlib, json, math, os, platform, secrets, sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from xml.etree import ElementTree as ET
import numpy as np
import mujoco
from sim import env, eval as judge

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'sim/policy.py'
TASKS = env.TASKS
N = 5000
NAMES = ['train','val','test','audit']
SCENE = env.scene
PINNED = ['sim/policy.py','bench.py','protocol/preregister.md','protocol/environment.sha256',
          'sim/env.py','sim/eval.py','sim/letters.py','assets/agilex_piper/piper.xml']
def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def snapshot():
    for line in (ROOT/'protocol/environment.sha256').read_text().splitlines():
        h, name = line.split()
        if digest(ROOT/name) != h:
            raise ValueError('Environment changed: '+name)
    return dict(files={f:digest(ROOT/f) for f in PINNED}, bytes=SOURCE.stat().st_size,
                python=platform.python_version(),numpy=np.__version__,mujoco=mujoco.__version__,
                machine=platform.machine())

def writefile(path, data):
    with path.open('x') as f:
        json.dump(data, f, indent=2,sort_keys=True)
        f.write('\n')

def shifted_scene(task, seed, word, **kw):
    """Displace movable bodies before model construction; keep targets and fixture fixed."""
    xml, mounts, goals = SCENE(task, seed, word, **kw)
    tree = ET.fromstring(xml)
    rng = np.random.default_rng([seed,0xD15F])
    for i in range(len(goals)):
        obj = tree.find(f"./worldbody/body[@name='item{i}']")
        x,y,z = map(float,obj.attrib['pos'].split())
        theta = rng.uniform(0, math.tau)
        r = EXTRA / 1000
        obj.set('pos',env.vec((x+r*math.cos(theta),y+r*math.sin(theta),z)))
    return ET.tostring(tree,encoding='unicode'), mounts, goals

def worker_init():
    import sim.policy
    # Standard trials go directly to the original scene builder.
    global EXTRA
    EXTRA=0

def evaluate(case):
    task, mm, seed = case
    global EXTRA
    EXTRA = mm
    env.scene = shifted_scene if mm else SCENE
    try:
        log = judge.trial((task, seed, 'JEPA'))
        if not isinstance(log['passed'],bool) or log['seed']!=seed:
            raise ValueError('Unexpected record')
    except Exception as e:
        log = dict(seed=seed,passed=False,reason='exception: '+repr(e))
    return dict(task=task,mm=mm,**log)

def cases(stage, tasks, shifts, n, key):
    rng=np.random.default_rng(key)
    start=(1<<52)+(NAMES.index(stage)<<50)
    # Separate random streams even for the scorer's secondary seed.
    seen=set()
    jobs=[]
    for mm in shifts:
        for t in tasks:
            for _ in range(n):
                while True:
                    s=int(rng.integers(start,start+(1<<50)-107))
                    if s not in seen and s+107 not in seen:
                        break
                seen.update((s,s+107))
                jobs.append((t,mm,s))
    return jobs

def run():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=NAMES)
    parser.add_argument('label')
    parser.add_argument('--tasks',nargs='+',type=int,choices=range(5),default=range(5))
    parser.add_argument('--mm',nargs='+',type=float,default=[0.,5.])
    parser.add_argument('--n',type=int,default=12)
    parser.add_argument('--jobs',type=int,default=8)
    parser.add_argument('--repeat',help='Reuse an existing training set on a new revision')
    parser.add_argument('--resume',action='store_true')
    opt=parser.parse_args()
    if not opt.label.replace('-','').replace('_','').isalnum() or min(opt.mm)<0 or min(opt.n,opt.jobs)<1:
        parser.error('invalid arguments')
    final = opt.stage=='test'
    if final and (opt.repeat or opt.label!='blind' or opt.mm!=[0.,5.] or list(opt.tasks)!=list(range(5))):
        parser.error('test requires label blind with the fixed protocol')
    meta=snapshot()
    if final and meta['bytes']>5000:
        parser.error('over budget')
    if opt.repeat and opt.stage!='train':
        parser.error('repeat only on train')
    folder=ROOT/('results' if opt.stage in ('test','audit') else 'experiments')/opt.label
    plan=folder/'plan.json'
    frozen=folder/'freeze.json'
    log=folder/'records.jsonl'
    if opt.resume:
        if (folder/'summary.json').exists() or json.loads(frozen.read_text())!=meta:
            raise RuntimeError('Already completed or files changed')
        manifest=json.loads(plan.read_text())
        if manifest['stage']!=opt.stage:
            raise RuntimeError('Wrong stage')
        if (folder/'plan.sha256').read_text().strip()!=digest(plan):
            raise RuntimeError('Plan changed')
    else:
        folder.mkdir(exist_ok=False)
        writefile(frozen,meta)
        (folder/'policy.txt').write_bytes(SOURCE.read_bytes())
        if opt.repeat:
            manifest=json.loads((ROOT/'experiments'/opt.repeat/'plan.json').read_text())
            if manifest['stage']!='train':
                raise ValueError('Only training batches can be replayed')
        else:
            key=secrets.randbits(128)
            n=N if final else opt.n
            groups=[TASKS[i] for i in opt.tasks]
            jobs=cases(opt.stage,groups,opt.mm,n,key)
            manifest=dict(stage=opt.stage,n=n,shifts=opt.mm,tasks=groups,key=str(key),jobs=jobs)
        writefile(plan,manifest)
        (folder/'plan.sha256').write_text(digest(plan)+'\n')
    jobs=[tuple(j) for j in manifest['jobs']]
    if len(set(jobs))!=len(jobs):
        raise ValueError('duplicate cases')
    counts=collections.defaultdict(collections.Counter)
    idx=0
    def mark(row):
        nonlocal idx
        if (row['task'],row['mm'],row['seed']) != jobs[idx]:
            raise ValueError('record does not match plan')
        stat=counts[f"{row['task']} {row['mm']:g}mm"]
        stat['n']+=1
        stat['ok']+=int(row['passed'])
        if not row['passed']:
            stat[row['reason']]+=1
        idx+=1
    if log.exists():
        for line in log.read_text().splitlines():
            mark(json.loads(line))
    print(opt.stage,opt.label,len(jobs),'cases,',meta['bytes'],'bytes, resume at',idx,flush=True)
    base=idx
    started=time.monotonic()
    with log.open('a',buffering=1) as output, ProcessPoolExecutor(opt.jobs,initializer=worker_init) as pool:
        while idx<len(jobs):
            stop=min(idx+max(200,opt.jobs*50),len(jobs))
            for row in pool.map(evaluate,jobs[idx:stop],chunksize=min(5,max(1,(stop-idx)//(4*opt.jobs)))):
                output.write(json.dumps(row,separators=(',',':'),allow_nan=False)+'\n')
                mark(row)
                if idx==len(jobs) or jobs[idx][:2]!=jobs[idx-1][:2]:
                    name=f"{row['task']} {row['mm']:g}mm"
                    if not final:
                        print(name,dict(counts[name]),flush=True)
            if final:
                print(idx,'/',len(jobs),'elapsed',round(time.monotonic()-started,1),flush=True)
            if digest(SOURCE)!=meta['files']['sim/policy.py']:
                raise RuntimeError('Policy modified while running')
    if snapshot()!=meta:
        raise RuntimeError('Files changed')
    summary=dict(stats=dict(counts),episodes=idx,run_s=round(time.monotonic()-started,3),
                 resumed_at=base,workers=opt.jobs,records_digest=digest(log),plan_digest=digest(plan))
    writefile(folder/'summary.json',summary)
    print(opt.label,idx,'in',summary['run_s'],'seconds',flush=True)
    if final:
        print(json.dumps(summary['stats'],indent=2))

if __name__=='__main__':
    run()
