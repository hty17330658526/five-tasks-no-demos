"""Read-only audit of the saved controller, manifests, seeds and full episode logs."""
from pathlib import Path
import json, argparse, hashlib, math
from collections import Counter, defaultdict
import numpy as np

ROOT=Path(__file__).resolve().parent
TASKS=('jepa_arrange','jepa_perturb','marker_insert','airpods_insert','rubiks_turn')
STAGES=('train','val','test','audit')

def require(condition, why):
    if not condition:
        raise ValueError(why)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def lower(k,n,alpha=.005):
    """Exact one-sided binomial lower endpoint via inversion of P[X >= k]."""
    if k==0:
        return 0.
    if k==n:
        return alpha**(1/n)
    misses=n-k
    lcs=[math.lgamma(n+1)-math.lgamma(i+1)-math.lgamma(n-i+1) for i in range(misses+1)]
    lo,hi=0.,1.
    for _ in range(55):
        p=(lo+hi)/2
        x=math.log(p)
        y=math.log1p(-p)
        q=math.fsum(math.exp(a+i*y+(n-i)*x) for i,a in enumerate(lcs))
        if q<alpha:lo=p
        else:hi=p
    return lo

def read(path):
    return json.loads(path.read_text())

def regenerate(plan):
    rng=np.random.default_rng(int(plan['key']))
    start=2**52 + 2**50*STAGES.index(plan['stage'])
    stop=start+2**50-107
    seen=set()
    for mm in plan['shifts']:
        for name in plan['tasks']:
            for _ in range(plan['n']):
                while True:
                    s=int(rng.integers(start,stop))
                    if not {s,s+107}.intersection(seen):
                        break
                seen.update((s,s+107))
                yield [name,mm,s]

def check_folder(path):
    plan=read(path/'plan.json')
    meta=read(path/'freeze.json')
    summary=read(path/'summary.json')
    jobs=plan['jobs']
    require(sha(path/'plan.json')==summary['plan_digest']==(path/'plan.sha256').read_text().strip(),path)
    require(sha(path/'records.jsonl')==summary['records_digest'],path)
    require(sha(path/'policy.txt')==meta['files']['sim/policy.py'],path)
    require(len((path/'policy.txt').read_bytes())==meta['bytes'],path)
    require(jobs==list(regenerate(plan)),f'Sampling plan mismatch: {path}')
    require(len(jobs)==summary['episodes'],path)
    stage=plan['stage']
    if stage=='test':
        require(plan['n']==5000 and plan['tasks']==list(TASKS) and plan['shifts']==[0.,5.],path)
        require(len(jobs)==50000 and meta['bytes']<=5000,path)
        for name,h in meta['files'].items():
            require(sha(ROOT/name)==h,f'File modified after freeze: {name}')
        require((path/'freeze.json').stat().st_mtime_ns<=(path/'plan.json').stat().st_mtime_ns,
                'Check freeze timestamp')
    groups=defaultdict(list)
    with (path/'records.jsonl').open() as f:
        for (task,mm,seed),line in zip(jobs,f,strict=True):
            r=json.loads(line)
            require([r['task'],r['mm'],r['seed']]==[task,mm,seed],r)
            require(type(r['passed'])==bool and ('reason' in r)!=r['passed'],r)
            if r['passed']:
                require(r['clearance_mm']>=65 and r['drift_mm']<=1.501,r)
                if task=='rubiks_turn':
                    require(r['dual_steps']>=540 and r['degrees']>=90 and
                            r['remaining_deg']<=1 and r['max_error_mm']<=4,r)
                else:
                    require(r['min_lift_mm']>=50 and r['min_grip_steps']>=200,r)
                    if task.startswith('jepa'):
                        require(r['max_error_mm']<=6,r)
                        if task=='jepa_perturb':
                            require(r['push_mm']>=25 and r['push_target'] in ('active','placed'),r)
                    if task=='airpods_insert':
                        require(r['max_error_mm']<=4 and r['yaw_error_deg']<=3.438,r)
                    if task=='marker_insert':
                        u,v=r['insertion_steps']
                        require(r['upright']==2 and u<v and r['max_error_mm']<=5,r)
            groups[f'{task} {mm:g}mm'].append(r)
    recomputed={}
    for name,rows in groups.items():
        stat=dict(n=len(rows),ok=sum(r['passed'] for r in rows))
        stat.update(Counter(r['reason'] for r in rows if not r['passed']))
        recomputed[name]=stat
    require(recomputed==summary['stats'],path)
    return plan,meta,groups

def metrics(rows):
    k=sum(r['passed'] for r in rows)
    n=len(rows)
    valid=[r for r in rows if r['passed']]
    m=dict(n=n,ok=k,failures=dict(Counter(r['reason'] for r in rows if not r['passed'])),
           rate=k/n,lower95_simultaneous=lower(k,n),passed=k*100>99*n)
    if valid:
        for field in ('max_error_mm','seconds','yaw_error_deg','push_mm','remaining_deg','min_lift_mm'):
            if field in valid[0]:
                m[field]=dict(zip(['min','median','p95','p99','max'],
                              map(float,np.percentile([r[field] for r in valid],[0,50,95,99,100]))))
    if any('push_target' in r for r in rows):
        m['pushes']={t:[sum(r['passed'] for r in rows if r.get('push_target')==t),
                          sum(r.get('push_target')==t for r in rows)]
                    for t in ['active','placed']}
    return m

def verify(preview=False, *, primary_only=False):
    for line in (ROOT/'protocol/environment.sha256').read_text().splitlines():
        h,p=line.split()
        require(sha(ROOT/p)==h,p)
    seen={k:set() for k in STAGES}
    test, rounds={},{}
    dirs=sorted((ROOT/'experiments').glob('*/plan.json'))
    if not preview:
        dirs+=([ROOT/'results/blind/plan.json'] if primary_only else
               sorted((ROOT/'results').glob('*/plan.json')))
    for entry in dirs:
        folder=entry.parent
        plan,meta,groups=check_folder(folder)
        stage=plan['stage']
        keys={s for _,_,s in plan['jobs']}
        require(len(keys)==len(plan['jobs']),folder)
        if stage!='train':
            require(seen[stage].isdisjoint(keys),folder)
        seen[stage].update(keys)
        if stage=='test':
            require(not test,'More than one test set')
            test={k:metrics(v) for k,v in groups.items()}
        rounds[folder.name]=dict(stage=stage,episodes=len(keys),bytes=meta['bytes'],
                                 ok=sum(r['passed'] for rs in groups.values() for r in rs),
                                 policy_sha256=meta['files']['sim/policy.py'])
    combined=set.union(*seen.values())
    require(len(combined)==sum(map(len,seen.values())),'seed leakage between stages')
    require(not any(s+107 in combined for s in combined),'secondary seed overlap')
    if not preview:
        require(len(test)==10 and len(seen['test'])==50000,'Missing blind results')
        require(any(info['stage']=='val' and info['policy_sha256']==sha(ROOT/'sim/policy.py')
                    for info in rounds.values()),'Frozen policy missing validation run')
    return dict(rounds=rounds,test=test,distinct={k:len(v) for k,v in seen.items()},
                policy_bytes=(ROOT/'sim/policy.py').stat().st_size,
                policy_sha256=sha(ROOT/'sim/policy.py'))

if __name__=='__main__':
    arg=argparse.ArgumentParser(description=__doc__)
    arg.add_argument('--dev',action='store_true')
    arg.add_argument('--json',action='store_true')
    opts=arg.parse_args()
    report=verify(opts.dev)
    if opts.json:
        print(json.dumps(report,indent=2))
    else:
        print('Distinct seeds',report['distinct'])
        print('Verified controller',report['policy_bytes'],'bytes',report['policy_sha256'])
        for label,m in report['test'].items():
            print(f"{label:23} {m['ok']}/{m['n']}   {m['rate']:.3%}   lower {m['lower95_simultaneous']:.4%}",m['failures'])
