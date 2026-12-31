"""Check paired comparisons, secondary tests, duplicate layouts and isolated reconstructions."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from verify import check_folder, metrics, read, require, sha, verify, TASKS, ROOT

RESULTS = ROOT/'results'


def check_extra(name, n, shifts, ref_files, versions):
    path = RESULTS/name
    plan, freeze, cells = check_folder(path)
    require(freeze['files']==ref_files and freeze['bytes']<=5000, path)
    require((freeze['mujoco'],freeze['numpy'])==versions, path)
    require(plan['n']==n and plan['tasks']==list(TASKS) and plan['shifts']==shifts
            and plan['stage']=='audit', path)
    require(len(cells)==len(shifts)*5, name)
    return {label:metrics(rows) for label, rows in cells.items()}


def check_ablation():
    contrasts = read(RESULTS/'ablation.json')
    require(contrasts['script_sha256']==sha(ROOT/'tools/ablate.py'), 'Ablation script changed')
    require(contrasts['training_plan']==sha(ROOT/'experiments/scout/plan.json'), 'Training set mismatch')
    require(contrasts['original']['sha256']==sha(ROOT/'sim/policy.py'), 'Wrong reference')
    source=(ROOT/'sim/policy.py').read_text()
    for old,new in contrasts['changes'].values():
        require(source.count(old)==1, old)
        source=source.replace(old,new)
    require(contrasts['ablated']['sha256']==hashlib.sha256(source.encode()).hexdigest(), 'Ablated source')
    plan=read(ROOT/'experiments/scout/plan.json')
    for task in (TASKS[1],TASKS[3],TASKS[4]):
        planned=[row for row in plan['jobs'] if row[:2]==[task,5]]
        full, ablated=[[row for row in contrasts[t]['rows'] if row['task']==task]
                       for t in ('original','ablated')]
        for seq in (full, ablated):
            require([[r['task'],r['mm'],r['seed']] for r in seq]==planned, 'Unmatched ablations')
        pairs=Counter(str(int(a['passed']))+str(int(b['passed'])) for a,b in zip(full,ablated,strict=True))
        summary=contrasts['summary'][task]
        require(pairs==summary['pairs'] and summary['n']==len(full)==180, task)
        require(summary['baseline']==sum(a['passed'] for a in full), task)
        require(summary['ablated']==sum(b['passed'] for b in ablated), task)
        require(summary['failures']==Counter(b['reason'] for b in ablated if not b['passed']), task)
    return contrasts['summary']


def check_replays(path, label, count):
    data=read(RESULTS/path)
    folder=ROOT/('experiments/gate' if label=='gate' else 'results/blind')
    _,meta,groups=check_folder(folder)
    require(data['batch']==label and data['plan_sha256']==sha(folder/'plan.json'), path)
    script=ROOT/('experiments/edits/recheck-pilot.py.txt' if label=='gate' else 'tools/recheck.py')
    require(data['script_sha256']==sha(script), path)
    require(all(meta['files'][name]==h for name,h in data['files'].items()), path)
    def key(row):
        return hashlib.sha256(str(row['seed']).encode('ascii')).digest()
    selected=[row for group in groups.values()
              for i,row in enumerate(sorted(group,key=key)) if i<count or not row['passed']]
    require(len(selected)==data['total'], path)
    wrong=[]
    for a,b in zip(selected,data['observed'],strict=True):
        require(all(a[k]==b[k] for k in ('task','mm','seed')), path)
        if a!=b:
            wrong.append(dict(expected=a,actual=b))
    require(data['mismatches']==wrong and len(selected)-len(wrong)==data['matched'], path)
    if label=='blind':
        require(not wrong, 'Isolated recheck mismatch')
    return dict(n=len(selected),identical=len(selected)-len(wrong),
                ok=sum(r['passed'] for r in data['observed']),
                decision_changes=sum(w['expected']['passed']!=w['actual']['passed'] for w in wrong))


def check_coverage(test):
    info=read(RESULTS/'coverage.json')
    require(info['plan_sha256']==sha(RESULTS/'blind/plan.json'), 'Coverage plan mismatch')
    require(info['batch']=='blind' and info['scenes']==50000, 'Incomplete coverage')
    require(info['unique_layouts_by_task']=={k:10000 for k in TASKS}, 'Repeated layout')
    require(info['repeated_layouts']==0 and
            info['compared_development_layouts']==dict(train=2450,val=2000),
            'Check training and validation layouts')
    require(set(info['cells'])==set(test), 'Missing coverage cell')
    for label,m in info['cells'].items():
        require(m['distinct_xy']==m['n']==test[label]['n'],label)
        keys=[]
        if label.startswith('jepa'):
            keys+=['left_to_right']
        if label.endswith(' 5mm'):
            keys+=['first_item_octants']
        for k in keys:
            require(sum(a for a,b in m[k].values())==test[label]['ok'],label)
            require(sum(b for a,b in m[k].values())==m['n'],label)
        if label.startswith('jepa_perturb'):
            require(sum(b for a,b in m.get('push_target',{}).values())>=test[label]['ok'],label)
    return info['cells']


def audit():
    data = verify()
    code, file = (ROOT/'protocol/additional-checks.sha256').read_text().split()
    require(sha(ROOT/file)==code,'Supplemental plan modified')
    meta=read(RESULTS/'blind/freeze.json')
    require((meta['mujoco'],meta['numpy'])==('3.15.0','2.2.6'), 'Wrong primary runtime')
    for name in ('sim/policy.py','bench.py','sim/eval.py','sim/env.py','sim/letters.py',
                 'assets/agilex_piper/piper.xml','protocol/environment.sha256','protocol/preregister.md'):
        require(meta['files'][name]==sha(ROOT/name), name)
    require(data['policy_sha256']=='94685afbf249cc46099f91a01718b978d228b1f76cbe4429d1d9ccdabeafbf70',
            'Controller differs')
    require(sha(RESULTS/'blind/plan.json')=='5c56f0dec29b0d93927cf98c6adc96da94c2c53709d0d1e7b4fff815eaa47d95',
            'Wrong test plan')
    pause=read(RESULTS/'blind/resume-notes.json')
    with (RESULTS/'blind/records.jsonl').open('rb') as stream:
        first=stream.read(pause['prefix_bytes'])
    require(first.count(b'\n')==pause['previous_completed']==8345 and
            hashlib.sha256(first).hexdigest()==pause['prefix_sha256']==
            '9bc404fa0e354312534acbe141abfcf40e53e53517b1cc90a040d155c3aa81a7',
            'Records preceding the pause have changed')
    data['upstream']=check_extra('upstream',2000,[0.,5.],meta['files'],('4.2.0','2.5.5'))
    data['stress8']=check_extra('stress8',500,[8.],meta['files'],('3.15.0','2.2.6'))
    from tools.shift_directions import analyze
    shifts=read(RESULTS/'stress8/directions.json')
    require(analyze()==shifts,'Reconstructed cube positions differ')
    data['directions']={k:v for k,v in shifts.items() if k!='rows'}
    data['coverage']=check_coverage(data['test'])
    data['replication']=check_replays('recheck.json','blind',32)
    data['pilot']=check_replays('version-pilot.json','gate',3)
    data['contrasts']=check_ablation()
    return data


def export(data, path):
    with path.open('w', newline='', encoding='utf-8-sig') as f:
        out=csv.writer(f)
        out.writerow(['batch','mujoco','task','extra_mm','success','n','success_rate',
                      'familywise_95pct_lower','max_error_mm_p95_on_success','failure_counts'])
        for name,version in [('test','3.15.0'),('upstream','4.2.0'),('stress8','3.15.0')]:
            for label,cell in data[name].items():
                task,mm=label.split()
                bound=cell['lower95_simultaneous'] if name!='stress8' else ''
                out.writerow([name,version,task,mm[:-2],cell['ok'],cell['n'],cell['rate'],bound,
                              round(cell['max_error_mm']['p95'],6) if 'max_error_mm' in cell else '',
                              json.dumps(cell['failures'],sort_keys=True)])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export', action='store_true', help='Regenerate summary.json and scores.csv')
    opts=parser.parse_args()
    data=audit()
    if opts.export:
        (RESULTS/'summary.json').write_text(json.dumps(data,indent=2)+'\n')
        export(data,RESULTS/'scores.csv')
    print('Verified',data['policy_bytes'],'bytes, distinct seeds',data['distinct'])
    for name in ['test','upstream','stress8']:
        print(name)
        for label,stat in data[name].items():
            bound=f"lower {stat['lower95_simultaneous']:.4%}" if name!='stress8' else ''
            print(f"{label:24s} {stat['ok']}/{stat['n']} {stat['rate']:.3%} {bound}",stat['failures'])
    print('Isolated replication:',data['replication'])
    print('Runtime pilot:',data['pilot'])
    print('Ablations:',data['contrasts'])
