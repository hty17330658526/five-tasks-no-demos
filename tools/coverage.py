"""Rebuild the XML inputs and measure the diversity of the recorded episodes.

No episode scores are inferred from the RNG. We join each verified log row to the
positions actually supplied to the physics solver, in the order of the manifest.
"""
import argparse
import collections
from concurrent.futures import ProcessPoolExecutor
import json
import math
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bench
import verify


def objects(xml):
    seq = []
    world = ET.fromstring(xml).find('worldbody')
    for body in world.findall('body'):
        if body.get('name', '').startswith('item'):
            verify.require(body.get('name') == 'item' + str(len(seq)), 'Unexpected item order')
            xyz = tuple(map(float, body.get('pos').split()))
            yaw = float(body.get('euler').split()[-1])
            seq.append((*xyz, yaw))
    return tuple(seq)


def scene_info(triple):
    task, mm, seed = triple
    base, mounts, goals = bench.SCENE(task, seed, 'JEPA')
    items = objects(base)
    directions = []
    if mm:
        bench.EXTRA = mm
        xml, m2, g2 = bench.shifted_scene(task, seed, 'JEPA')
        verify.require((mounts, goals) == (m2, g2), 'Unexpected fixture change')
        shifted = objects(xml)
        for p, q in zip(items, shifted, strict=True):
            dx, dy = q[0] - p[0], q[1] - p[1]
            verify.require(p[2:] == q[2:] and abs(math.hypot(dx, dy)*1000 - mm)<1e-9,
                           'Offset does not match plan')
            directions.append(int((math.atan2(dy, dx) % math.tau) * 8 / math.tau) % 8)
        items = shifted
    verify.require(len(items) == len(goals), 'Missing items')
    return items, directions


def characterize(task, rows, executor, seen):
    letters = task.startswith('jepa')
    coords = []
    orders = collections.defaultdict(list)
    arcs = collections.defaultdict(list)
    impulses = collections.defaultdict(list)
    all_directions = collections.Counter()
    triples = [(r['task'], r['mm'], r['seed']) for r in rows]
    for row,(poses, directions) in zip(rows, executor.map(scene_info, triples, chunksize=32), strict=True):
        # Ignore even yaw and goal changes when looking for repeated positions.
        xy = tuple((p[0], p[1]) for p in poses)
        verify.require(xy not in seen[task], f'Repeated XY layout for {task}')
        seen[task].add(xy)
        coords.append(poses)
        if letters:
            word = ''.join('JEPA'[i] for i in sorted(range(4), key=lambda i: poses[i][0]))
            orders[word].append(row['passed'])
        if directions:
            all_directions.update(directions)
            arcs[str(directions[0])].append(row['passed'])
        if 'push_target' in row:
            impulses[row['push_target']+'-'+'JEPA'[row['push_index']]].append(row['passed'])
    def counts(items):
        return {k: [sum(v),len(v)] for k,v in sorted(items.items())}
    a = np.asarray(coords)*np.asarray([1000,1000,1000,180/math.pi])
    desc = dict(n=len(coords), distinct_xy=len(set(tuple((p[0],p[1]) for p in row) for row in coords)),
                item_ranges=[dict(x_mm=[float(item[:,0].min()),float(item[:,0].max())],
                                  y_mm=[float(item[:,1].min()),float(item[:,1].max())],
                                  yaw_deg=[float(item[:,3].min()),float(item[:,3].max())])
                             for item in a.transpose(1,0,2)])
    if orders:
        desc['left_to_right'] = counts(orders)
    if impulses:
        desc['push_target'] = counts(impulses)
    if arcs:
        desc['first_item_octants'] = counts(arcs)
        desc['all_item_octants'] = {str(k):v for k,v in sorted(all_directions.items())}
    return desc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', choices=['gate','blind','upstream','stress8'],default='blind')
    parser.add_argument('--jobs', type=int, default=5)
    parser.add_argument('--save', type=Path)
    opt = parser.parse_args()
    if opt.save and opt.save.exists():
        parser.error('Use a new output file')
    folder = bench.ROOT / ('experiments' if opt.batch=='gate' else 'results') / opt.batch
    plan, meta, groups = verify.check_folder(folder)
    verify.require(meta['numpy']==np.__version__, 'Use the NumPy version used for sampling')
    stats = {}
    seen = collections.defaultdict(set)
    with ProcessPoolExecutor(opt.jobs) as pool:
        previous = {}
        if opt.batch=='blind':
            # Replay each development layout once, including failed training
            # cases. Matched training comparisons intentionally reuse seeds.
            for manifest in sorted((bench.ROOT/'experiments').glob('*/plan.json')):
                prior = verify.read(manifest)
                verify.require(prior['stage'] in ('train','val'), manifest)
                for task,mm,seed in prior['jobs']:
                    previous[(task, mm, seed)] = prior['stage']
        dev_counts = collections.Counter()
        for job, (poses, dirs) in zip(previous, pool.map(scene_info, previous, chunksize=32), strict=True):
            xy = tuple((p[0],p[1]) for p in poses)
            verify.require(xy not in seen[job[0]], 'Repeated development layout across different jobs')
            seen[job[0]].add(xy)
            dev_counts[previous[job]] += 1
        before = {k:len(v) for k,v in seen.items()}
        for label, rows in groups.items():
            info = characterize(rows[0]['task'], rows, pool, seen)
            stats[label] = info
            print(label, info['distinct_xy'], 'XY layouts,', len(info.get('left_to_right', {})),
                  'letter orders,', len(info.get('first_item_octants', {})), 'octants', flush=True)
    result = dict(batch=opt.batch, plan_sha256=verify.sha(folder/'plan.json'),
                  numpy=np.__version__, scenes=len(plan['jobs']),
                  unique_layouts_by_task={k:len(v)-before.get(k,0) for k,v in seen.items()},
                  compared_development_layouts=dict(dev_counts), repeated_layouts=0, cells=stats)
    if opt.save:
        with opt.save.open('x') as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
            f.write('\n')


if __name__=='__main__':
    main()
