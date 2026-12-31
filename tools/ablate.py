"""Paired experiments on the existing scout training set only.

Each modification affects one task. The three disjoint task-specific edits share
one temporary file. The real sim/policy.py is never written or monkey-patched.
"""
import argparse
import collections
from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import verify
from tools import recheck

ROOT = verify.ROOT
EDITS = {
    'jepa_perturb': ('    if letters:\n     # Include previously placed letters',
                     '    if False:\n     # Include previously placed letters'),
    'airpods_insert': ('     C+=C-complex(*s.p[i,:2])', '     pass'),
    'rubiks_turn': ('   c=complex(*s.p[0,:2])', '   c=center'),
}


def run(cases, jobs, ablate):
    with tempfile.TemporaryDirectory(prefix='piper-contrast-') as tmp:
        path = Path(tmp)
        for name in recheck.FILES:
            (path / name).parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(ROOT / name, path / name)
        shutil.copyfile(recheck.HERE, path / 'run.py')
        file = path / 'sim/policy.py'
        if ablate:
            source = file.read_text()
            for old,new in EDITS.values():
                verify.require(source.count(old)==1, 'Ambiguous ablation point')
                source = source.replace(old, new)
            file.write_text(source)
        start = time.monotonic()
        result = subprocess.run([sys.executable,'-I','-B','run.py','_isolated',str(jobs)],
            input=json.dumps(cases), stdout=subprocess.PIPE, text=True, check=True, cwd=path)
        rows = [json.loads(s) for s in result.stdout.splitlines()]
        for case, row in zip(cases, rows, strict=True):
            verify.require(case==[row[k] for k in ('task','mm','seed')], 'Crossed results')
            verify.require(not row.get('reason','').startswith('exception:'), row)
        return dict(sha256=verify.sha(file), elapsed_s=round(time.monotonic()-start,3), rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs', type=int, default=4)
    parser.add_argument('--save', type=Path)
    args = parser.parse_args()
    if args.save and args.save.exists():
        parser.error('Use a new output file')
    path = ROOT / 'experiments/scout'
    plan, meta, _ = verify.check_folder(path)
    verify.require(plan['stage']=='train', 'Use train only')
    cases = [c for c in plan['jobs'] if c[0] in EDITS and c[1]==5]
    verify.require(len(cases)==3*180, 'Wrong train subset')
    verify.require(verify.sha(ROOT/'sim/policy.py') == verify.sha(ROOT/'experiments/gate/policy.txt'),
                   'Use only the validated controller')
    ref = run(cases, args.jobs, False)
    alt = run(cases, args.jobs, True)
    stats = {}
    for task in EDITS:
        pairs = [(a,b) for a,b in zip(ref['rows'],alt['rows'],strict=True) if a['task']==task]
        counts = collections.Counter(('1' if a['passed'] else '0')+('1' if b['passed'] else '0')
                                    for a,b in pairs)
        metrics = dict(n=len(pairs), baseline=sum(a['passed'] for a,b in pairs),
                       ablated=sum(b['passed'] for a,b in pairs), pairs=dict(counts),
                       failures=dict(collections.Counter(b['reason'] for a,b in pairs if not b['passed'])))
        if task=='jepa_perturb':
            metrics['pushes']={k:[sum(b['passed'] for a,b in pairs if a['push_target']==k),
                                  sum(a['push_target']==k for a,b in pairs)]
                               for k in ('active','placed')}
        stats[task] = metrics
        print(task, metrics)
    result = dict(summary=stats, training_plan=verify.sha(path/'plan.json'),
                  script_sha256=verify.sha(Path(__file__)), changes=EDITS, original=ref, ablated=alt)
    if args.save:
        with args.save.open('x') as f:
            json.dump(result, f, indent=2)
            f.write('\n')


if __name__=='__main__':
    main()
