"""Render paired *training* examples with and without individual feedback rules.

The controller variants are loaded only here, in this separate replay process.
No sim files, policy parameters, scores or physics states are changed on disk.
"""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.capture import animated
from tools.extended import check_ablation
import verify
import sim.policy as module
from verify import ROOT


def main():
    summary = check_ablation()
    data = verify.read(ROOT/'results/ablation.json')
    source = (ROOT/'sim/policy.py').read_text()
    for old,new in data['changes'].values():
        source=source.replace(old,new)
    with tempfile.TemporaryDirectory(prefix='piper-training-') as tmp:
        target = Path(tmp)/'variant.py'
        target.write_text(source)
        verify.require(verify.sha(target)==data['ablated']['sha256'],'Changed ablation')
        spec = importlib.util.spec_from_file_location('variant', target)
        testmodule = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(testmodule)
        reference = module.Policy
        clips = {}
        for task in summary:
            pairs = zip(data['original']['rows'], data['ablated']['rows'], strict=True)
            pair = next(((a,b) for a,b in pairs
                         if a['task']==task and a['passed'] and not b['passed']),None)
            if pair is None:
                continue
            good, bad = pair
            print(task, good['seed'], bad['reason'],flush=True)
            on = animated(good)
            try:
                module.Policy = testmodule.Policy
                off = animated(bad)
            finally:
                module.Policy = reference
            clips[task] = dict(on=on,off=off)
    output=ROOT/'report/paired.json'
    output.write_text(json.dumps(dict(summary=summary, clips=clips),separators=(',',':')))
    print(output,output.stat().st_size)


def capture_primary_miss():
    """Replay the only failed primary row after the full test has ended."""
    _,_,groups=verify.check_folder(ROOT/'results/blind')
    losses=[r for rows in groups.values() for r in rows if not r['passed']]
    verify.require(len(losses)==1 and losses[0]['task']=='rubiks_turn','Check the failed scene')
    angles=[]
    clip=animated(losses[0],angles)
    verify.require(round(angles[-1],3)==losses[0]['degrees'],'Wrong final angle')
    verify.require(len(angles)*2==round(losses[0]['seconds']*1000),'Wrong duration')
    clip['turn_deg']=angles
    clip['turn_dt_ms']=2
    report=ROOT/'report/miss.json'
    report.write_text(json.dumps(clip,separators=(',',':')))
    print('Recorded primary failure',losses[0]['seed'],'at',angles[-1],'deg')


if __name__=='__main__':
    if '--only-miss' not in sys.argv:
        main()
    if (ROOT/'results/blind/summary.json').is_file():
        capture_primary_miss()
