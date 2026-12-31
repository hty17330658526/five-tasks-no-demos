"""One-shot launch guard. Requires the same validated policy and unmodified scorer."""
import sys, argparse, time, json, subprocess, resource, datetime, os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import bench, verify
ROOT=bench.ROOT

if __name__=='__main__':
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('--jobs',type=int,default=10)
    args.add_argument('--resume',action='store_true')
    args=args.parse_args()
    plan,meta,groups=verify.check_folder(ROOT/'experiments/gate')
    if plan['stage']!='val' or len(groups)!=10 or meta!=bench.snapshot():
        sys.exit('Validation version or task set differs')
    for key,rows in groups.items():
        if len(rows)<200 or sum(r['passed'] for r in rows)/len(rows)<=.99:
            sys.exit(f'Validation gate not met for {key}')
    verify.verify(preview=True)
    subprocess.run([sys.executable,'tools/preflight.py'],cwd=ROOT,check=True)
    cmd=['-B','-u','bench.py','test','blind','--jobs',str(args.jobs)]
    if args.resume:
        cmd.append('--resume')
    started=datetime.datetime.now(datetime.timezone.utc)
    start=time.perf_counter()
    old=resource.getrusage(resource.RUSAGE_CHILDREN)
    subprocess.run([sys.executable,*cmd],cwd=ROOT,check=True)
    used=resource.getrusage(resource.RUSAGE_CHILDREN)
    elapsed=time.perf_counter()-start
    bench.writefile(ROOT/'results/blind'/('cost-'+started.strftime('%Y%m%dT%H%M%SZ')+'.json'),
        dict(argv=cmd,started_at=started.isoformat(),elapsed_s=elapsed,
             user_s=used.ru_utime-old.ru_utime,system_s=used.ru_stime-old.ru_stime,
             single_process_peak_mib=used.ru_maxrss/(1024**2 if sys.platform=='darwin' else 1024)))
    subprocess.run([sys.executable,'verify.py'],cwd=ROOT,check=True)
