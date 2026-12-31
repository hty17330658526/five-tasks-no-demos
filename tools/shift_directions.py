"""Exploratory direction breakdown of the 8 mm cube stress test. No physics rerun."""
from collections import Counter
from pathlib import Path
import sys, math, json, argparse
from xml.etree import ElementTree as ET

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import verify
import bench

FOLDER = verify.ROOT/'results/stress8'


def coordinates(xml):
    body = ET.fromstring(xml).find("./worldbody/body[@name='item0']")
    return tuple(map(float,body.get('pos').split()))


def analyze():
    plan, frozen, groups = verify.check_folder(FOLDER)
    verify.require(frozen['files']==bench.snapshot()['files'],'Frozen source mismatch')
    rows=groups['rubiks_turn 8mm']
    labels=('right','right_up','up','left_up','left','left_down','down','right_down')
    cells={k:Counter() for k in labels}
    left=Counter()
    details=[]
    bench.EXTRA=8
    for r in rows:
        args=('rubiks_turn',r['seed'],'JEPA')
        before, mounts, goal=bench.SCENE(*args)
        after, other, target=bench.shifted_scene(*args)
        verify.require((mounts,goal)==(other,target) and mounts[0][0]<0<mounts[1][0], 'Mounts')
        x,y,z=coordinates(before)
        a,b,c=coordinates(after)
        dx,dy=(a-x)*1000,(b-y)*1000
        verify.require(abs(math.hypot(dx,dy)-8)<1e-9 and c==z,'Shift')
        deg=math.degrees(math.atan2(dy,dx))%360
        sector=labels[int(((deg+22.5)%360)//45)]
        cells[sector]['n']+=1
        cells[sector]['ok']+=int(r['passed'])
        if not r['passed']:
            cells[sector][r['reason']]+=1
        side='negative_x' if dx<0 else 'positive_x'
        left[side+'_n']+=1
        left[side+'_failed']+=int(not r['passed'])
        details.append(dict(seed=r['seed'],shift_deg=round(deg,6),sector=sector,
                            x_mm=round(a*1000,6),y_mm=round(b*1000,6),passed=r['passed']))
    verify.require(len(details)==500 and sum(r['ok'] for r in cells.values())==379,'Missing trials')
    return dict(plan_sha256=verify.sha(FOLDER/'plan.json'),source_sha256=verify.sha(Path(__file__)),
                note='Post hoc. Sectors are centered on multiples of 45 degrees. Positive x is right.',
                half_planes=dict(left), sectors={k:dict(v) for k,v in cells.items()},rows=details)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--save',action='store_true')
    args=parser.parse_args()
    data=analyze()
    if args.save:
        with (FOLDER/'directions.json').open('x') as out:
            json.dump(data,out,indent=2)
            out.write('\n')
    print(data['half_planes'])
    for k,c in data['sectors'].items():
        print(k,c)
