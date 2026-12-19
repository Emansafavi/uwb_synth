#!/usr/bin/env python3
"""Generate distinct, deterministic 20-second two-tag interaction trajectories."""
import argparse
import hashlib
import json
import math
import random
from pathlib import Path

SEED = 20261216
DURATION_S = 20
HZ = 20
# Five ordered waypoints per tag. Every family approaches near the centre once.
FAMILIES = {
    'approach_depart': (
        [(1,1),(2,2),(4,3),(6,4),(7,5)],
        [(7,5),(6,4),(4,3),(2,2),(1,1)]),
    'diagonal_crossing': (
        [(1,5),(3,4),(4,3),(5,2),(7,1)],
        [(7,1),(5,2),(4,3),(3,4),(1,5)]),
    'curved_orbit': (
        [(2,3),(3,5),(2,2),(5,1),(6,3)],
        [(6,3),(5,1),(6,4),(3,5),(2,3)]),
    'follow_and_pass': (
        [(1,1),(3,1),(4,3),(6,4),(4,5)],
        [(1,4),(2,2),(4,3),(6,3),(2,5)]),
    'zone_sweep': (
        [(1,1),(2,5),(2,1),(6,1),(7,5)],
        [(7,5),(6,1),(6,5),(2,5),(1,1)]),
    'pause_and_meet': (
        [(1,3),(4,3),(4,3),(4,3),(7,3)],
        [(7,3),(7,3),(4,3),(1,3),(1,3)]),
}


def smooth_path(waypoints, knots, seconds):
    segment = next((i for i in range(4) if seconds < knots[i+1]), 3)
    u = max(0.0, min(1.0, (seconds-knots[segment])/(knots[segment+1]-knots[segment])))
    u = u*u*(3-2*u)
    a,b = waypoints[segment],waypoints[segment+1]
    return (a[0]*(1-u)+b[0]*u, a[1]*(1-u)+b[1]*u)


def generate(index):
    family = list(FAMILIES)[index//5]
    variant = index%5
    rng = random.Random(SEED+index)
    flip_x = variant in (1,3)
    flip_y = variant in (2,3)
    meet_indices = (1,3) if family in ('curved_orbit','zone_sweep') else (2,)
    meetings = {k:(4+rng.uniform(-.8,.8),3+rng.uniform(-.8,.8)) for k in meet_indices}
    paths = []
    for tag, template in enumerate(FAMILIES[family]):
        points=[]
        for k,(x,y) in enumerate(template):
            if k in meet_indices:
                x,y = meetings[k][0]+(tag*.16),meetings[k][1]+(tag*.12)
            else:
                x += rng.uniform(-.25,.25)
                y += rng.uniform(-.25,.25)
            if flip_x: x=8-x
            if flip_y: y=6-y
            points.append((max(.5,min(7.5,x)),max(.5,min(5.5,y))))
        paths.append(points)
    middle=(6.5,8,10,12,13.5)[variant]+rng.uniform(-.35,.35)
    knots=[0,middle/2,middle,(middle+DURATION_S)/2,DURATION_S]
    tags={}
    for tag in (0,1):
        values=[]
        for n in range(DURATION_S*HZ):
            x,y=smooth_path(paths[tag],knots,n/HZ)
            values.append(dict(timestamp=round(n/HZ,3),x=round(x,4),y=round(y,4)))
        tags[f'tag_{tag}']=values
    return dict(scenario_name=f'{family}_v{variant+1:02d}',family=family,
                variant=variant+1,seed=SEED+index,duration_seconds=DURATION_S,
                timebase='relative_seconds',tags=tags)

def metrics(scenario):
    a,b=(scenario['tags'][f'tag_{tag}'] for tag in (0,1))
    separation=[math.hypot(x['x']-y['x'],x['y']-y['y']) for x,y in zip(a,b)]
    near=[d<.75 for d in separation]
    speeds=[]
    for path in (a,b):
        speeds += [math.hypot(path[i]['x']-path[i-1]['x'],path[i]['y']-path[i-1]['y'])*HZ
                   for i in range(1,len(path))]
    return dict(min_pair_m=min(separation),max_pair_m=max(separation),
                near_ticks=sum(near),
                near_passes=sum(value and (i==0 or not near[i-1]) for i,value in enumerate(near)),
                max_speed_m_s=max(speeds))


def write_many(directory, count=30):
    if count!=30: raise ValueError('This batch is designed for exactly 30 unique scenarios')
    directory.mkdir(parents=True,exist_ok=False)
    files=[]; seen=set()
    for index in range(count):
        scenario=generate(index)
        facts=metrics(scenario)
        paths=scenario['tags']
        digest=hashlib.sha256(json.dumps(paths,sort_keys=True).encode()).hexdigest()
        if digest in seen: raise ValueError('Duplicate trajectory')
        seen.add(digest)
        if not (facts['min_pair_m']<.75 and facts['max_pair_m']>2.5 and
                facts['near_ticks']>=8 and facts['max_speed_m_s']<3):
            raise ValueError(f'Invalid movement in {scenario["scenario_name"]}: {facts}')
        scenario['trajectory_sha256']=digest
        scenario['movement_metrics']=facts
        path=directory/f'{index+1:02d}_{scenario["scenario_name"]}.json'
        path.write_text(json.dumps(scenario,indent=2)+'\n')
        files.append(path)
    return files


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('output_dir',type=Path)
    args=parser.parse_args()
    files=write_many(args.output_dir)
    print(f'Generated {len(files)} unique 20-second scenarios in {args.output_dir}')
