"""Display-only great-circle bridges. Never alter raw evidence or pricing."""
import math,json
from observe import nm,SOURCE,LICENSE
from pathlib import Path

def arc(a,b):
    def vec(p):
        y,x=map(math.radians,p)
        return math.cos(y)*math.cos(x),math.cos(y)*math.sin(x),math.sin(y)
    u,v=vec(a),vec(b)
    angle=math.acos(max(-1,min(1,sum(i*j for i,j in zip(u,v)))))
    n=max(1,math.ceil(nm(a,b)/35))
    pts=[a]
    for i in range(1,n):
        l=math.sin(angle*(1-i/n))
        r=math.sin(angle*i/n)
        x,y,z=[l*s+r*t for s,t in zip(u,v)]
        pts.append([round(math.degrees(math.atan2(z,math.hypot(x,y))),5),round(math.degrees(math.atan2(y,x)),5)])
    return pts+[b]

def geo(parts):
    # Cut at the antimeridian so flat maps cannot draw across the world.
    lines=[]
    for part in parts:
        line=[]
        for lat,lon in part:
            if line and abs(lon-line[-1][0])>180:
                x,y=line[-1]
                edge=180 if x>0 else -180
                dx=lon+2*edge-x
                cross=y+(lat-y)*(edge-x)/dx if dx else y
                line.append([edge,cross])
                lines.append(line)
                line=[[-edge,cross]]
            line.append([lon,lat])
        if len(line)>1: lines.append(line)
    return lines

def layers(report):
    features=[]
    for key,v in report['routes'].items():
        a,b,plane=key.split('-')
        e=v['example']
        if not e['ground']: continue
        tracks=e['segments']
        gaps=[arc(i[-1],j[0]) for i,j in zip(tracks,tracks[1:])]
        extra=sum(nm(g[0],g[-1]) for g in gaps)
        props=dict(origin=a,destination=b,aircraft=plane,region=v['region'],date=v['example_day'],
            observations=v['observations'],review_only=True,complete=e['complete'],qualified=v['qualified'],
            gap_minutes=e['missing_minutes'],observed_nm=e['observed_nm'],estimated_gap_nm=round(extra,1),
            example_total_nm=round(extra+e['observed_nm'],1),elapsed_minutes=v['elapsed_minutes'],
            elapsed_samples=v['elapsed_samples'],median_nm=v['median_nm'],median_minutes=v['median_minutes'])
        for kind,parts,color in [('observed',tracks,'#009b89'),('estimated great circle',gaps,'#ed9121')]:
            if parts:
                style={'stroke':color,'stroke-width':2}
                if parts is gaps: style['stroke-dasharray']='6 5'
                features.append(dict(type='Feature',properties=dict(**props,kind=kind,**style),
                    geometry=dict(type='MultiLineString',coordinates=geo(parts))))
    return dict(type='FeatureCollection',features=features,source=SOURCE,license=LICENSE)

def save(report,name):
    Path(name).write_text(json.dumps(layers(report),allow_nan=False,separators=(',',':')))
