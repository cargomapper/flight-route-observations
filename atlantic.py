"""Atlantic historical evidence. No interpolation, identity export or quote writes."""
import csv, datetime as dt, gzip, io, json, math, os, re, statistics, tarfile, tempfile, urllib.request
from collections import defaultdict, Counter
from pathlib import Path
from observe import fetch,nm,TYPES,SOURCE,LICENSE,write

PLANES = {p for p in TYPES if p.startswith(('B74','B75','B76','B77','B78','A30','A31','A33','A34','A35','A38','IL','MD','DC','A124','A32'))}
def index(stream):
    grid=defaultdict(list)
    for r in csv.DictReader(stream):
        c=r['iata_code']
        if not re.fullmatch('[A-Z]{3}',c) or r['type'] not in ('large_airport','medium_airport','small_airport'): continue
        y,x=float(r['latitude_deg']),float(r['longitude_deg'])
        grid[math.floor(y),math.floor(x)].append((c,r['continent'],(y,x),r['type'],r['elevation_ft']))
    return grid

def endpoint(grid,row):
    t,y,x,h,flag=row
    i,j=math.floor(y),math.floor(x)
    options=sorted((nm((y,x),a[2]),a) for u in range(i-1,i+2) for v in range(j-1,j+2) for a in grid.get((u,v),()))
    if not options or (len(options)>1 and options[1][0]-options[0][0]<1): return
    d,a=options[0]
    if a[3]=='small_airport' or d>3: return
    if h!='ground' and (not a[4] or d>2.5 or not -300<=h-float(a[4])<=1200): return
    return a

def market(a,b):
    for west,east in ((a,b),(b,a)):
        if west[1] in ('NA','SA') and west[2][1]<-32 and east[1] in ('EU','AF','AS') and -26<east[2][1]<62:
            if nm(west[2],east[2])>=1800:
                return west[1]

def evidence(rows,a,b):
    region=market(a,b)
    if not region or len(rows)<25: return
    duration=rows[-1][0]-rows[0][0]
    direct=nm(a[2],b[2])
    if not 10800<=duration<=72000 or not 270<=direct*3600/duration<=660: return
    segments=[]; missing=0; observed=0; minimum=0; last=None
    for t,y,x,h,flag in rows:
        if not (-80<y<88 and -175<x<95) or flag&2 and last: return
        split=last is None
        if last:
            gap=t-last[0]
            if not 0<gap<=21600: return
            d=nm(last[1:3],(y,x))
            if d>gap*780/3600+.22: return
            minimum+=d
            split=gap>300 or bool(flag&1)
            if split:
                if gap>300 and (min(last[3],0 if h=='ground' else h)<18000 or d*3600/gap<290 or not -85<(x+last[2])/2<0): return
                missing+=gap
            else: observed+=d
        if split: segments.append([])
        segments[-1].append((t,round(y,3),round(x,3)))
        last=(t,y,x,0 if h=='ground' else h)
    if minimum>direct*1.35 or missing>duration*.75: return
    # Require Atlantic longitude passage in the east/west direction.
    if min(a[2][1],b[2][1])<-120 and max(r[1] for r in rows)>82: return
    if any(abs(u[2]-v[2])>110 for u,v in zip(rows,rows[1:])): return
    paths=[]
    for seg in segments:
        if len(seg)<2: continue
        out=[seg[0]]
        for r in seg[1:-1]:
            if r[0]-out[-1][0]>=120: out.append(r)
        out.append(seg[-1])
        paths.append([list(r[1:]) for r in out])
    if not paths or (missing and len(paths)<2): return
    if nm(paths[0][0],a[2])>3.2 or nm(paths[-1][-1],b[2])>3.2: return
    ground=rows[0][3]==rows[-1][3]=='ground'
    complete=not missing and ground
    return dict(region=region,minutes=round(duration/60,1),ground=ground,complete=complete,
                missing_minutes=round(missing/60,1),observed_nm=round(observed,1),
                direct_nm=round(direct,1),segments=paths)

def process(doc,grid,prior,cut):
    # State stays on the runner. A low approach, a landing or a leg marker ends continuity.
    chain=prior
    base=doc['timestamp']
    trace=doc['trace']
    for i,r in enumerate(trace):
        t,y,x,h=base+r[0],r[1],r[2],r[3]
        if not cut<=t<cut+86400: continue
        if h!='ground' and (not isinstance(h,(int,float)) or not math.isfinite(h)):
            chain=[]; continue
        row=(t,y,x,h,r[6])
        if chain and (t<=chain[-1][0] or t-chain[-1][0]>21600 or t-chain[0][0]>72000): chain=[]
        if r[6]&2 and h!='ground': chain=[]
        low=h=='ground' or h<13000
        if low and (not chain or h=='ground' or chain[-1][3]!='ground' and chain[-1][3]>=13000 or t-chain[0][0]>10800):
            dest=endpoint(grid,row)
            if dest:
                if chain and t-chain[0][0]>=10800:
                    # Prefer a real touchdown over a preceding position on final approach.
                    if h!='ground':
                        for later in trace[i+1:i+121]:
                            if later[0]-r[0]>180 or later[6]&2: break
                            if later[3]=='ground':
                                if nm(dest[2],later[1:3])<=3:
                                    chain.append(row)
                                    dest=None
                                break
                        if dest is None: continue
                    origin=endpoint(grid,chain[0])
                    if origin:
                        result=evidence(chain+[row],origin,dest)
                        if result: yield origin[0]+'-'+dest[0]+'-'+doc['t'],result
                chain=[row]
                continue
        if h=='ground': chain=[]
        elif chain: chain.append(row)
    prior[:]=chain if chain and chain[-1][0]>=cut+64800 and chain[-1][3]!='ground' else []

def read_day(stream,grid,carry,cut):
    groups=defaultdict(list); following={}; count=Counter()
    with tarfile.open(fileobj=stream,mode='r|*',bufsize=2**20) as tar:
        for m in tar:
            if not m.isfile() or not re.search(r'/trace_full_[0-9a-f]{6}\.json$',m.name) or m.size>16000000: continue
            try:
                with gzip.GzipFile(fileobj=io.BytesIO(tar.extractfile(m).read())) as f:
                    data=f.read(32000001)
                if len(data)>32000000: continue
                # Skip decoding the very large trace array when the header rules out a type.
                header=data[:512].split(b'"trace"',1)[0]
                plane=re.search(rb'"t"\s*:\s*"([A-Z0-9]{2,4})"',header)
                if plane and plane.group(1).decode() not in PLANES: continue
                doc=json.loads(data)
                if doc.get('t') not in PLANES: continue
                count['matched']+=1
                k=(m.name.split('/')[-1],doc['t'])
                chain=carry.pop(k,[])
                for key,result in process(doc,grid,chain,cut):
                    groups[key].append(result)
                if chain: following[k]=chain
            except (OSError,ValueError,TypeError,KeyError,IndexError,EOFError):
                count['errors']+=1
    print(dict(count),'pairs',len(groups),'remaining',len(following),flush=True)
    if count['matched']<100 or count['errors']>.01*count['matched']: raise ValueError('Incomplete archive')
    return groups,following

def report(days):
    pool=defaultdict(list)
    for day,groups in sorted(days.items()):
        for k,rs in groups.items():
            # Approaches alone can confuse adjacent airports. Retain them only
            # in the raw daily research file, never in the map layer.
            for sample in rs:
                if sample['ground']:
                    pool[k].append((day,sample))
    routes={}
    for k,rows in sorted(pool.items()):
        center=statistics.median(r['minutes'] for _,r in rows)
        timed=[(day,r) for day,r in rows if abs(r['minutes']/center-1)<=.1]
        repeated=len(timed)>=3 and len(set(day for day,r in timed))>=2
        whole=[(d,r) for d,r in rows if r['complete']]
        good=[]
        if whole:
            miles=statistics.median(r['observed_nm'] for d,r in whole)
            minutes=statistics.median(r['minutes'] for d,r in whole)
            good=[(d,r) for d,r in whole if abs(r['observed_nm']/miles-1)<=.07 and abs(r['minutes']/minutes-1)<=.2]
        ready=len(good)>=3 and len(set(d for d,r in good))>=2
        d,r=min(good or rows,key=lambda z:(not z[1]['complete'],z[1]['missing_minutes'],not z[1]['ground']))
        routes[k]=dict(region=r['region'],observations=len(rows),full=len(whole),qualified=ready,
            elapsed_minutes=round(statistics.median(r['minutes'] for _,r in timed),1) if repeated else None,
            elapsed_samples=len(timed) if repeated else 0,
            median_nm=round(statistics.median(x['observed_nm'] for _,x in good),1) if ready else None,
            median_minutes=round(statistics.median(x['minutes'] for _,x in good),1) if ready else None,
            example_day=d,example=r)
    return dict(source=SOURCE,license=LICENSE,review_only=True,days=sorted(days),routes=routes)

def main():
    end=dt.datetime.now(dt.timezone.utc).date()-dt.timedelta(days=1)
    with urllib.request.urlopen('https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/airports.csv',timeout=90) as f:
        grid=index(io.StringIO(f.read().decode('utf-8-sig')))
    if len(grid)<1000: raise ValueError('Incomplete airport data')
    days={}; carry={}
    cache=Path('atlantic-days.json.gz')
    if cache.exists():
        with gzip.open(cache) as f:
            days={k:v for k,v in json.load(f).items() if 0<=(end-dt.date.fromisoformat(k)).days<30}
    # Retain historical daily results. Always rescan the prior UTC day for carry.
    window=(1,0) if str(end-dt.timedelta(days=1)) in days else (2,1,0)
    if str(end) in days and len(window)==2:
        window=()
    for i in window:
        day=end-dt.timedelta(days=i)
        with tempfile.TemporaryFile() as f:
            print('Reading',day,flush=True)
            try: fetch(day,f)
            except RuntimeError:
                if i==0 and days: break
                raise
            cut=dt.datetime.combine(day,dt.time(),tzinfo=dt.timezone.utc).timestamp()
            groups,carry=read_day(f,grid,carry,cut)
            if i==0 or i==1 and str(day) not in days: days[str(day)]=groups
    result=report(days)
    write(cache,days)
    write('atlantic.json.gz',result)
    with gzip.open(cache) as f,gzip.open('atlantic.json.gz') as g:
        if report(json.load(f))!=json.load(g): raise ValueError('Mismatch')
    from bridges import save
    save(result,"atlantic-estimates.geojson")
    features=[]
    for key,v in result['routes'].items():
        a,b,plane=key.split('-')
        e=v['example']
        features.append(dict(type='Feature',properties=dict(origin=a,destination=b,aircraft=plane,
            date=v['example_day'],review_only=True,complete=e['complete'],qualified=v['qualified'],
            gap_minutes=e['missing_minutes'],observations=v['observations'],
            elapsed_minutes=v['elapsed_minutes'],elapsed_samples=v['elapsed_samples'],
            median_nm=v['median_nm'],median_minutes=v['median_minutes']),
            geometry=dict(type='MultiLineString',coordinates=[[[x,y] for y,x in part] for part in e['segments']])))
    Path('atlantic.geojson').write_text(json.dumps(dict(type='FeatureCollection',features=features,
        source=SOURCE,license=LICENSE),allow_nan=False,separators=(',',':')))
    lines=['## Atlantic historical observations','Review only. Ground sightings at both ends. Gaps are omitted. Elapsed times can include unseen stops. No aircraft configuration inferred.']
    for region in ('NA','SA'):
        items=[(k,v) for k,v in result['routes'].items() if v['region']==region]
        lines.append(f"### {region} • {len(items)} combinations, {sum(v['qualified'] for k,v in items)} repeated complete tracks")
        lines+=['|Direction and type|Reports|Complete|Example gap (min)|Repeated elapsed (min)|','|---|---:|---:|---:|---:|']
        for k,v in sorted(items,key=lambda p:(not p[1]['qualified'],not p[0].endswith(('B744','B748','B77L','B763','A332')), -p[1]['observations']))[:40]:
            lines.append(f"|{k}|{v['observations']}|{v['full']}|{v['example']['missing_minutes']}|{v['elapsed_minutes'] or '—'}|")
    print('\n'.join(lines))
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f: f.write('\n'.join(lines)+'\n')

if __name__=='__main__': main()
