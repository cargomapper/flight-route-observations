"""East Asia departures only. Keep partial observations distinct from gap estimates."""
import csv,datetime as dt,gzip,io,json,math,os,re,tarfile,tempfile,urllib.request
from collections import defaultdict,Counter
from pathlib import Path
from observe import fetch,nm,TYPES,write
from atlantic import index,endpoint,report
from bridges import save
ORIGINS=('HKG','PVG','TSN','SZX')

def airports(data):
    grid=index(io.StringIO(data))
    markets={}
    for row in csv.DictReader(io.StringIO(data)):
        if row['type'] not in ('large_airport','medium_airport'): continue
        if row['iso_country']=='US': markets[row['iata_code']]='US'
        elif row['continent']=='EU': markets[row['iata_code']]='Europe'
    return grid,markets

def sample(rows,region):
    duration=rows[-1][0]-rows[0][0]
    direct=nm(rows[0][1:3],rows[-1][1:3])
    if len(rows)<20 or not 10800<=duration<=79200 or not 250<=direct*3600/duration<=660: return
    parts=[]; missing=observed=lower=0
    prev=None
    for t,y,x,h,flag in rows:
        if not (-90<=y<=90 and -180<=x<=180): return
        split=not prev
        if prev:
            gap=t-prev[0]
            d=nm(prev[1:3],(y,x))
            if flag&2 or not 0<gap<=36000 or d>gap*780/3600+.22: return
            lower+=d
            split=gap>300 or flag&1
            if split:
                if gap>300 and (min(prev[3],h)<18000 or d*3600/gap<285): return
                missing+=gap
            else: observed+=d
        if split: parts.append([])
        parts[-1].append((t,round(y,4),round(x,4)))
        prev=t,y,x,h,flag
    if missing>.85*duration or lower>direct*1.5: return
    tracks=[]
    for part in parts:
        if len(part)<2: continue
        out=[part[0]]
        for r in part[1:-1]:
            if r[0]-out[-1][0]>=90: out.append(r)
        out.append(part[-1])
        tracks.append([list(r[1:]) for r in out])
    if not tracks or missing and len(tracks)<2: return
    if nm(tracks[0][0],rows[0][1:3])>.1 or nm(tracks[-1][-1],rows[-1][1:3])>.1: return
    return dict(region=region,minutes=round(duration/60,1),ground=True,complete=not missing,
                missing_minutes=round(missing/60,1),observed_nm=round(observed,1),
                direct_nm=round(direct,1),segments=tracks)

def process(doc,grid,markets,chain,cut,stats):
    base=doc['timestamp']
    for r in doc['trace']:
        t,y,x,h=base+r[0],r[1],r[2],r[3]
        if not cut<=t<cut+86400:continue
        if chain and (t<=chain[-1][0] or t-chain[-1][0]>36000 or t-chain[0][0]>79200 or r[6]&2): chain.clear()
        if h=='ground':
            if not chain and not (21<y<41 and 112<x<123):continue
            row=(t,y,x,0,r[6])
            airport=endpoint(grid,(t,y,x,h,r[6]))
            code=airport[0] if airport else ''
            if chain and code in markets:
                origin=endpoint(grid,(*chain[0][:3],'ground',0))[0]
                result=sample(chain+[row],markets[code])
                if result: yield origin+'-'+code+'-'+doc['t'],result
            chain.clear()
            if code in ORIGINS:
                stats[code]+=1
                chain.append(row)
        elif chain:
            if not isinstance(h,(int,float)) or not math.isfinite(h): chain.clear()
            else: chain.append((t,y,x,h,r[6]))
    if chain and chain[-1][0]<cut+50400:chain.clear()

def scan(stream,grid,markets,prior,cut):
    groups=defaultdict(list); carry={}; stats=Counter(); prior_names={k[0] for k in prior}
    with tarfile.open(fileobj=stream,mode='r|*',bufsize=2**20) as tar:
        for m in tar:
            if not m.isfile() or not re.search(r'/trace_full_[0-9a-f]{6}\.json$',m.name) or m.size>16000000: continue
            try:
                with gzip.GzipFile(fileobj=io.BytesIO(tar.extractfile(m).read())) as f:
                    data=f.read(32000001)
                if len(data)>32000000:continue
                stats['files']+=1
                name=m.name.split('/')[-1]
                if name not in prior_names and (b'ground' not in data or not re.search(rb',\s*(?:2[12]|3[019]|40)\.\d+,\s*1(?:1[34]|17|21)\.\d+,\s*"ground"',data)): continue
                doc=json.loads(data)
                if doc.get('t') not in TYPES:continue
                ident=(name,doc['t'])
                chain=prior.pop(ident,[])
                for key,result in process(doc,grid,markets,chain,cut,stats):
                    groups[key].append(result)
                if chain:carry[ident]=chain
            except (OSError,ValueError,TypeError,KeyError,IndexError,EOFError):
                stats['errors']+=1
    print(dict(stats),'pairs',len(groups),'overnight',len(carry),flush=True)
    if stats['files']<100 or stats['errors']>stats['files']*.01:raise ValueError('Incomplete archive')
    return groups,carry

def main():
    end=dt.datetime.now(dt.timezone.utc).date()-dt.timedelta(days=1)
    with urllib.request.urlopen('https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/airports.csv',timeout=90) as f:
        grid,markets=airports(f.read().decode('utf-8-sig'))
    if len(grid)<1000 or len(markets)<100: raise ValueError('Airport index incomplete')
    cache=Path('asia-days.json.gz')
    days={}; carry={}
    if cache.exists():
        with gzip.open(cache) as f:
            days={k:v for k,v in json.load(f).items() if 0<=(end-dt.date.fromisoformat(k)).days<30}
    window=(1,0) if str(end-dt.timedelta(days=1)) in days else (2,1,0)
    if str(end) in days and len(window)==2:window=()
    for i in window:
        day=end-dt.timedelta(days=i)
        with tempfile.TemporaryFile() as f:
            print('Reading',day,flush=True)
            try:fetch(day,f)
            except RuntimeError:
                if i==0 and days:break
                raise
            cut=dt.datetime.combine(day,dt.time(),tzinfo=dt.timezone.utc).timestamp()
            groups,carry=scan(f,grid,markets,carry,cut)
            if i<2 and str(day) not in days: days[str(day)]=groups
    result=report(days)
    write(cache,days);write('asia.json.gz',result);save(result,'asia.geojson')
    with gzip.open(cache) as f,gzip.open('asia.json.gz') as g:
        if report(json.load(f))!=json.load(g):raise ValueError('Mismatch')
    lines=['## Departures to Europe and the United States','Historical review only. Amber lines are estimates.','|From|Market|Records|Directions|Complete records|','|---|---|---:|---:|---:|']
    for a in ORIGINS:
        for reg in ('Europe','US'):
            items={k:v for k,v in result['routes'].items() if k.startswith(a+'-') and v['region']==reg}
            lines.append(f"|{a}|{reg}|{sum(v['observations'] for v in items.values())}|{len(set(k[:7] for k in items))}|{sum(v['full'] for v in items.values())}|")
    print('\n'.join(lines))
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:f.write('\n'.join(lines)+'\n')
if __name__=='__main__':main()
