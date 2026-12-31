"""Collect preregistered checks sequentially, respecting a single worker budget.

Call once after the primary test. The runner skips complete batches, or continues
an interrupted audit with the existing plan. It does not alter the controller.
"""
from pathlib import Path
import argparse
import datetime
import json
import os
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import verify

OUT = ROOT / 'results'
PYTHON = sys.executable


def invoke(interpreter, *args):
    call = [str(interpreter), '-B', '-u', *map(str,args)]
    print('Starting', *call[3:], flush=True)
    start = time.monotonic()
    subprocess.run(call,cwd=ROOT,check=True)
    print('Finished in', round(time.monotonic()-start,2), 'seconds',flush=True)


def run_batch(label, interpreter, n, shifts, workers):
    path = OUT / label
    if (path/'summary.json').is_file():
        verify.check_folder(path)
        return
    command = ['bench.py','audit',label,'--n',n,'--mm',*shifts,'--jobs',workers]
    if (path/'plan.json').is_file():
        command.append('--resume')
    start = datetime.datetime.now(datetime.timezone.utc)
    invoke(interpreter,*command)
    verify.check_folder(path)
    print('Verified',label,'segment begun at',start.isoformat(),flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--upstream-python',type=Path,required=True,help='Interpreter for MuJoCo 4.2.0')
    parser.add_argument('--jobs',type=int,default=3)
    args=parser.parse_args()
    upstream=args.upstream_python.absolute()  # Do not resolve the venv symlink.
    workers=args.jobs
    if workers<=0 or not upstream.is_file():
        parser.error('Select a valid Python and a positive worker count')
    for name in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS','MKL_NUM_THREADS'):
        os.environ[name]='1'
    plan,meta,_=verify.check_folder(OUT/'blind')
    verify.require(plan['stage']=='test' and meta['bytes']<=5000,'Primary run incomplete')
    for exe,mj,np in [(PYTHON,'3.15.0','2.2.6'),(upstream,'4.2.0','2.5.5')]:
        invoke(exe,'-c',f'import mujoco, numpy; assert (mujoco.__version__,numpy.__version__)==({mj!r},{np!r})')
    for filename,script,options in (
        ('recheck.json','recheck.py',['--per-cell',32]),
        ('coverage.json','coverage.py',['--batch','blind']),
        ('ablation.json','ablate.py',[]),
    ):
        if not (OUT/filename).exists():
            invoke(PYTHON,'tools/'+script,*options,'--jobs',workers,'--save','results/'+filename)
    if not (ROOT/'report/paired.json').is_file():
        invoke(PYTHON,'tools/paired_clips.py')
    # The audit stage samples a separate seed range. Its rows are never pooled
    # with the preregistered primary test, including when all runs pass.
    run_batch('stress8',PYTHON,500,[8],workers)
    if not (OUT/'stress8/directions.json').exists():
        invoke(PYTHON,'tools/shift_directions.py','--save')
    run_batch('upstream',upstream,2000,[0,5],workers)
    invoke(PYTHON,'tools/extended.py','--export')
    invoke(PYTHON,'report/build.py')


if __name__=='__main__':
    main()
