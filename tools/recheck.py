"""Repeat saved episodes in an isolated directory, with no dependency on bench.py.

By default, take the 32 smallest SHA-256(seed) in each cell, plus every failure.
The worker receives only the requested (task, mm, seed) triples, never the answers.
"""
import argparse
import collections
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve()
PROJECT = HERE.parents[1]
FILES = ('sim/env.py', 'sim/eval.py', 'sim/letters.py', 'sim/policy.py',
         'assets/agilex_piper/piper.xml')


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def isolated_init():
    global env, scorer, np, original_scene
    if not sys.flags.isolated:
        raise RuntimeError('Isolated interpreter required')
    src = HERE.parent / 'sim'
    sys.path.insert(0, str(src))
    import env, eval as scorer, letters, policy
    import numpy as np
    for mod in (env, scorer, letters, policy):
        if Path(mod.__file__).resolve().parent != src:
            raise ImportError(mod.__file__)
    original_scene = env.scene


def repeat(triple):
    task, mm, seed = triple

    def displaced(*args, **kw):
        xml, bases, goals = original_scene(*args, **kw)
        tree = ET.fromstring(xml)
        items = [b for b in tree.find('worldbody').findall('body')
                 if b.get('name', '').startswith('item')]
        items.sort(key=lambda b: int(b.get('name')[4:]))
        if len(items) != len(goals):
            raise RuntimeError('Item count mismatch')
        angles = np.random.default_rng([seed, 0xD15F]).uniform(0, 2 * math.pi, len(items))
        for b, theta in zip(items, angles, strict=True):
            x, y, z = map(float, b.get('pos').split())
            radius = mm / 1000
            x += radius * math.cos(theta)
            y += radius * math.sin(theta)
            b.set('pos', f'{x} {y} {z}')
        return ET.tostring(tree, encoding='unicode'), bases, goals

    env.scene = displaced if mm else original_scene
    try:
        row = scorer.trial((task, seed, 'JEPA'))
    except Exception as exc:
        row = dict(seed=seed, passed=False, reason='exception: ' + repr(exc))
    finally:
        env.scene = original_scene
    return dict(task=task, mm=mm, **row)


def child(jobs):
    cases = json.load(sys.stdin)
    with ProcessPoolExecutor(jobs, initializer=isolated_init) as pool:
        for row in pool.map(repeat, cases, chunksize=3):
            print(json.dumps(row, allow_nan=False, separators=(',', ':')), flush=True)


def select(folder, args):
    def read(name):
        return json.loads((folder / name).read_text())
    summary = read('summary.json')  # never open an unfinished batch
    plan = read('plan.json')
    frozen = read('freeze.json')
    if any(digest(PROJECT / f) != frozen['files'][f] for f in FILES):
        raise ValueError('Policy or environment has changed')
    if (summary['plan_digest'] != digest(folder / 'plan.json')
            or summary['records_digest'] != digest(folder / 'records.jsonl')):
        raise ValueError('Manifest or log changed')
    groups = collections.defaultdict(list)
    with (folder / 'records.jsonl').open() as records:
        for triple, line in zip(plan['jobs'], records, strict=True):
            row = json.loads(line)
            if [row['task'], row['mm'], row['seed']] != triple:
                raise ValueError('Order mismatch')
            groups[tuple(triple[:2])].append(row)
    def rank(row):
        return hashlib.sha256(str(row['seed']).encode('ascii')).digest()
    selected = []
    for group in groups.values():
        for i, row in enumerate(sorted(group, key=rank)):
            if args.seed is not None:
                take = row['seed'] == args.seed
            else:
                take = args.all or i < args.per_cell or not row['passed']
            if take:
                selected.append(row)
    if not selected:
        raise ValueError('No matching episode')
    return selected, frozen, summary


def parent():
    ap = argparse.ArgumentParser(description=__doc__)
    batches = ap.add_mutually_exclusive_group()
    batches.add_argument('--validation', action='store_true', help='Use the validation set')
    batches.add_argument('--batch', choices=['blind','upstream','stress8'], default='blind')
    ap.add_argument('--jobs', type=int, default=3)
    size = ap.add_mutually_exclusive_group()
    size.add_argument('--all', action='store_true')
    size.add_argument('--seed', type=int)
    size.add_argument('--per-cell', type=int, default=32)
    ap.add_argument('--save', type=Path, help='New JSON file for the replication audit')
    args = ap.parse_args()
    if min(args.jobs, args.per_cell) < 1 or (args.save and args.save.exists()):
        ap.error('Use positive counts and a new output path')
    folder = PROJECT / ('experiments/gate' if args.validation else 'results/'+args.batch)
    expected, frozen, summary = select(folder, args)
    cases = [[r['task'], r['mm'], r['seed']] for r in expected]
    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix='piper-recheck-') as tmp:
        root = Path(tmp).resolve()
        for name in FILES:
            dst = root / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(PROJECT / name, dst)
            if digest(dst) != frozen['files'][name]:
                raise ValueError('Unexpected file content')
        shutil.copyfile(HERE, root / 'run.py')
        proc = subprocess.run([sys.executable, '-I', '-B', 'run.py', '_isolated', str(args.jobs)],
                              input=json.dumps(cases), stdout=subprocess.PIPE, text=True,
                              cwd=root, check=True)
    observed = [json.loads(line) for line in proc.stdout.splitlines()]
    pairs = list(zip(expected, observed, strict=True))
    mismatches = [dict(expected=a, actual=b) for a,b in pairs if a != b]
    counts = collections.Counter(f"{r['task']} {r['mm']:g}mm" for r in expected)
    result = dict(batch=folder.name, matched=len(pairs)-len(mismatches), total=len(pairs),
                  jobs=args.jobs, elapsed_s=round(time.perf_counter()-started, 3),
                  files={name: frozen['files'][name] for name in FILES},
                  script_sha256=digest(HERE), plan_sha256=summary['plan_digest'],
                  counts=dict(counts), mismatches=mismatches, observed=observed)
    if args.save:
        with args.save.open('x') as f:
            json.dump(result, f, indent=2)
            f.write('\n')
    print(f"{result['matched']}/{len(pairs)} records identical in {result['elapsed_s']} s")
    if args.seed is not None:
        print(json.dumps(observed[0], indent=2))
    if mismatches:
        print(json.dumps(mismatches[:3], indent=2))
        sys.exit('Differences found')


if __name__ == '__main__':
    if sys.argv[1:2] == ['_isolated']:
        child(int(sys.argv[2]))
    else:
        parent()
