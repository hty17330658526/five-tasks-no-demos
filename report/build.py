"""Package the trajectories and measured metrics in a single offline HTML file."""
from pathlib import Path
import argparse,json,sys
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
import verify
opts=argparse.ArgumentParser()
mode=opts.add_mutually_exclusive_group()
mode.add_argument('--validation',action='store_true',help='Use only validation data when building a preview')
mode.add_argument('--primary',action='store_true',help='Build the primary report before supplemental runs')
args=opts.parse_args()
data=verify.read(here/'validation.json')
gate=verify.ROOT/'experiments/gate'
source=verify.ROOT/'sim/policy.py'
verify.require(verify.sha(source)==data['policy'],'Demo policy mismatch')
plan,meta,groups=verify.check_folder(gate)
for clip in data['clips']:
    rec=clip['record']
    assert rec in groups[rec['task']+' 5mm']
    assert rec['passed']
if args.validation:
    stats={k:verify.metrics(v) for k,v in groups.items()}
else:
    from tools.extended import audit,check_ablation,check_coverage,check_replays
    if args.primary:
        summary=verify.verify(primary_only=True)
        if all((here/f).exists() for f in ('miss.json','paired.json')):
            summary['contrasts']=check_ablation()
            summary['coverage']=check_coverage(summary['test'])
            summary['replication']=check_replays('recheck.json','blind',32)
    else:
        summary=audit()
        data['directions']=verify.read(verify.ROOT/'results/stress8/directions.json')
    stats=summary['test']
if not args.validation and 'contrasts' in summary:
    data['extra']={k:summary[k] for k in ('upstream','stress8','coverage','replication','distinct') if k in summary}
    paired=verify.read(here/'paired.json')
    ablation=verify.read(verify.ROOT/'results/ablation.json')
    verify.require(summary['contrasts']==paired['summary'],'Invalid comparison summary')
    for task,clips in paired['clips'].items():
        a,b=clips['on']['record'],clips['off']['record']
        pairs=zip(ablation['original']['rows'],ablation['ablated']['rows'],strict=True)
        first=next((x,y) for x,y in pairs if x['task']==task and x['passed'] and not y['passed'])
        verify.require((a,b)==first and a['seed']==b['seed'],'Mismatched comparison clips')
    data['paired']=paired
    miss=verify.read(here/'miss.json')
    verify.require(miss['record'] in verify.read(verify.ROOT/'results/recheck.json')['observed']
                   and not miss['record']['passed'], 'Failure not independently replayed')
    verify.require(round(miss['turn_deg'][-1],3)==miss['record']['degrees'] and
                   len(miss['turn_deg'])*miss['turn_dt_ms']==round(1000*miss['record']['seconds']),
                   'Angle history does not match score')
    data['miss']=miss
data.update(stats=stats,source=source.read_text(),bytes=source.stat().st_size,blind=not args.validation)
html=(here/'index.template').read_text().replace('__APP__',(here/'app.js').read_text()).replace('__SCENE__',(here/'scene.js').read_text())
html=html.replace('__CONTENT__',json.dumps(data,separators=(',',':'),ensure_ascii=False).replace('<',r'\u003c'))
file=here/('preview.html' if args.validation else 'index.html')
file.write_text(html)
print(file,file.stat().st_size)
