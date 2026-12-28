"""Generate historical research candidates from adsb.lol daily archives."""
import csv
import freighters
import os
from overnight import split_at_midnight, join_boundary
import datetime as dt
import gzip
import io
import json
import math
import re
import statistics
import subprocess
import tarfile
import tempfile
import urllib.error
import urllib.request
from collections import defaultdict, Counter
from pathlib import Path

TYPES = set("""B732 B733 B734 B735 B736 B737 B738 B739 B38M B39M B741 B742 B743
B744 B748 B74R B752 B753 B762 B763 B764 B772 B773 B77L B77W B788 B789 B78X
A306 A30B A310 A318 A319 A320 A321 A20N A21N A332 A333 A338 A339 A343 A346
A359 A35K A388 IL76 IL96 T204 AN12 A124 AN26 AN74 AT43 AT45 AT46 AT72 AT75
AT76 MD11 DC10 DC85 B462 B463 E190 E195 C208 SF34 F27 F50 DH8D""".split())
SOURCE = 'https://www.adsb.lol/'
LICENSE = 'https://opendatacommons.org/licenses/odbl/1-0/'


def nm(a, b):
    y, x, v, u = map(math.radians, (*a, *b))
    h = math.sin((y-v)/2)**2 + math.cos(y)*math.cos(v)*math.sin((x-u)/2)**2
    return 6880.13 * math.asin(math.sqrt(min(1, h)))


def airports(stream, countries=None):
    grid = defaultdict(list)
    for row in csv.DictReader(stream):
        code = row['iata_code']
        if row['type'] in ('large_airport','medium_airport','small_airport') and re.fullmatch('[A-Z]{3}', code):
            y, x = float(row['latitude_deg']), float(row['longitude_deg'])
            if countries is not None and row.get('iso_country'):
                countries[code] = row['iso_country']
            grid[math.floor(y), math.floor(x)].append((code, (y,x)))
    return grid


def nearest(grid, pos):
    y, x = map(math.floor, pos)
    matches = sorted((nm(pos, p), c) for i in range(y-1,y+2)
                     for j in range(x-1,x+2)
                     for c,p in grid.get((i,(j+180)%360-180), ()))
    if matches and matches[0][0] <= 3 and (len(matches)<2 or matches[1][0]-matches[0][0] > .5):
        return matches[0][1]


def measure(points):
    if len(points)<8 or any(not (-90<=y<=90 and -180<=x<=180) for t,y,x in points):
        return
    elapsed = points[-1][0]-points[0][0]
    if not 600 <= elapsed <= 80000:
        return
    total = 0
    shape = []
    last = -math.inf
    for a,b in zip(points,points[1:]):
        gap = b[0]-a[0]
        if not 0 < gap <= 300:
            return
        d = nm(a[1:],b[1:])
        if d > gap*750/3600+.12:
            return
        total += d
        if a[0]-last >= 90:
            shape.append([round(z,3) for z in a[1:]])
            last = a[0]
    direct = nm(points[0][1:],points[-1][1:])
    if direct < 40 or total > direct*1.55 or not 100 <= total*3600/elapsed <= 680:
        return
    shape.append([round(z,3) for z in points[-1][1:]])
    return [round(total,1),round(elapsed/60,1),shape]


def legs(doc, grid):
    plane = doc.get('t')
    if plane not in TYPES:
        return
    chain = []
    for row in doc['trace']:
        t,y,x,alt = row[:4]
        if row[6] & 3:
            chain = []
        if alt == 'ground':
            if len(chain)>=8 and 0<t-chain[-1][0]<=90 and nm(chain[-1][1:],(y,x))<5:
                start, end = nearest(grid,chain[0][1:]),nearest(grid,(y,x))
                if start and end and start!=end:
                    result = measure(chain+[(t,y,x)])
                    if result:
                        yield '-'.join((start,end,plane)),result
            chain = [(t,y,x)]
        elif chain and isinstance(alt,(float,int)) and 0<t-chain[-1][0]<=(90 if len(chain)==1 else 300):
            chain.append((t,y,x))
        else:
            chain = []


def scan(file,grid,midnight=None,tails=None,collect_tails=False,cargo=None):
    counts = Counter()
    groups = defaultdict(list)
    with tarfile.open(fileobj=file,mode='r|*',bufsize=1024**2) as archive:
        for member in archive:
            if not member.isfile() or not re.search(r'/trace_full_[0-9a-f]{6}\.json$',member.name):
                continue
            counts['traces'] += 1
            if member.size>16000000:
                counts['oversize'] += 1
                continue
            raw = archive.extractfile(member).read()
            try:
                with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                    data = stream.read(32000001)
                if len(data)>32000000:
                    counts['oversize'] += 1
                    continue
                doc = json.loads(data)
                if doc.get('t') in TYPES:
                    counts['matched'] += 1
                    address = member.name.rsplit('_',1)[1][:6]
                    matched = freighters.match(doc,address)
                    if doc.get('t') in freighters.FLEET:
                        counts['screened_traces'] += 1
                        if isinstance(doc.get('r'),str) and doc['r'].strip():
                            counts['labelled_traces'] += 1
                    if matched:
                        counts['freighter_traces'] += 1
                    if midnight is not None:
                        identity = (member.name.split('/')[-1],doc['t'])
                        if collect_tails:
                            tail = split_at_midnight(doc, midnight, True)
                            if tail:
                                tails[identity] = (tail, doc['r'] if matched else None)
                            continue
                        tail, prior_match = tails.pop(identity, (None,False))
                        if tail:
                            joined = join_boundary(doc, midnight, tail)
                            if joined:
                                for key,sample in legs(joined,grid):
                                    groups[key].append(sample)
                                    if cargo is not None and matched and prior_match == doc['r']:
                                        cargo.setdefault(key,[]).append(sample)
                                    counts['overnight'] += 1
                                    counts['observations'] += 1
                    for key,sample in legs(doc,grid):
                        groups[key].append(sample)
                        if cargo is not None and matched:
                            cargo.setdefault(key,[]).append(sample)
                        counts['observations'] += 1
            except (OSError,ValueError,TypeError,KeyError,IndexError,EOFError):
                counts['malformed'] += 1
            if counts['traces']%10000==0:
                print(dict(counts),flush=True)
    if (not groups and not collect_tails) or not counts["matched"] or counts['malformed'] > .01*counts['traces']:
        raise ValueError(dict(counts))
    return groups,counts


def candidates(days):
    pool = defaultdict(list)
    for day,groups in sorted(days.items(), reverse=True):
        for key,rows in groups.items():
            pool[key].extend((day,*row) for row in rows)
    result = {}
    for key,rows in pool.items():
        distance = statistics.median(r[1] for r in rows)
        duration = statistics.median(r[2] for r in rows)
        good = [r for r in rows if abs(r[1]/distance-1)<=.07 and abs(r[2]/duration-1)<=.2]
        dates = sorted(set(r[0] for r in good))
        if len(good)>=3 and len(dates)>=2:
            best = min(good,key=lambda r:abs(r[1]-distance))
            result[key] = dict(samples=len(good),dates=dates,
                median_nm=round(statistics.median(r[1] for r in good),1),
                median_minutes=round(statistics.median(r[2] for r in good),1),
                example_nm=best[1],example_day=best[0],lat_lon=best[3])
    return result


def fetch(day, target):
    repo = f'adsblol/globe_history_{day.year}'
    for channel in ('prod','staging'):
        tag = f'v{day:%Y.%m.%d}-planes-readsb-{channel}-0'
        try:
            req=urllib.request.Request(f'https://api.github.com/repos/{repo}/releases/tags/{tag}')
            if os.environ.get('GITHUB_ACTIONS') and os.environ.get('GH_TOKEN'):
                req.add_unredirected_header('Authorization','Bearer '+os.environ['GH_TOKEN'])
            with urllib.request.urlopen(req,timeout=60) as f:
                items = json.load(f)['assets']
        except urllib.error.HTTPError as error:
            if error.code==404:
                continue
            raise
        parts = sorted((a['name'],a['size']) for a in items if re.fullmatch(re.escape(tag)+r'\.tar\.[a-z]{2}',a['name']))
        if not parts:
            continue
        if sum(size for _,size in parts)>10000000000:
            raise ValueError('Archive too large')
        for i,(name,size) in enumerate(parts):
            if name != tag+'.tar.a'+chr(97+i):
                raise ValueError('Missing part')
            print(name,size,flush=True)
            before = target.tell()
            url = f'https://github.com/{repo}/releases/download/{tag}/{name}'
            subprocess.run(['curl','-fsSL','--max-time','900',url],stdout=target,check=True)
            if target.tell()-before!=size:
                raise ValueError('Incomplete download')
        target.seek(0)
        return tag
    raise RuntimeError(f'No release for {day}')


def write(path,data):
    with gzip.open(path,'wt',compresslevel=3) as f:
        json.dump(data,f,separators=(',',':'),allow_nan=False)


HEAVY = set('B742 B744 B748 B77L B772 B77W B763 B762 MD11 A306 A332 A333 IL76 A124'.split())

def summary(days,result,overnight,countries=None):
    countries = countries or {}
    def international(key):
        a,b,_ = key.split('-')
        return a in countries and b in countries and countries[a]!=countries[b]
    pool = Counter()
    for groups in days.values():
        for key, samples in groups.items():
            if key.split('-')[-1] in HEAVY:
                pool[key] += len(samples)
    lines = ['## Large aircraft • historical review only',
             'Aircraft type does not establish a cargo flight. Times are observed minutes, not block times.',
             f'Overnight observations across all types in upgraded daily files: {overnight}.',
             '', '|Direction and type|Samples|Days|Median NM|Minutes|',
             '|---|---:|---:|---:|---:|']
    for key in sorted(pool,key=lambda k:(not international(k),not k.split('-')[-1].startswith('B74'),-pool[k],k)):
        if key in result:
            r = result[key]
            lines.append(f"|{key}|{r['samples']}|{len(r['dates'])}|{r['median_nm']}|{r['median_minutes']}|")
    lines += ['', '### Watchlist • insufficient evidence, excluded from routes',
              'Counts below are observations before consistency checks.']
    for plane in sorted(HEAVY):
        items = [f'{k[:7]} ({n})' for k,n in sorted(pool.items(),key=lambda i:(not international(i[0]),-i[1],i[0])) if k.endswith('-'+plane) and k not in result]
        if items:
            lines.append('- '+plane+' '+', '.join(items[:12]))
    lines += ['', '### Other international routes for review',
              'Selected aircraft types, up to 60 repeated observations by route and type.',
              '', '|Direction and type|Samples|Days|Median NM|Minutes|',
              '|---|---:|---:|---:|---:|']
    other = [k for k in result if international(k) and k.endswith(('-B738','-B733','-B734','-B752','-A320','-A321','-AT72'))]
    for k in sorted(other,key=lambda k:(-result[k]['samples'],k))[:60]:
        r=result[k]
        lines.append(f"|{k}|{r['samples']}|{len(r['dates'])}|{r['median_nm']}|{r['median_minutes']}|")
    return '\n'.join(lines)+'\n'

def main():
    end = dt.datetime.now(dt.timezone.utc).date()-dt.timedelta(days=1)
    days = {}
    screened = {}
    overnight = 0
    for i in range(7):
        name = str(end-dt.timedelta(days=i))
        path = Path(name+'.json.gz')
        if path.exists():
            with gzip.open(path,'rt') as f:
                daily = json.load(f)
                days[name] = daily['routes']
                if 'freighter' in daily:
                    screened[name] = daily['freighter']
                overnight += daily['counts'].get('overnight',0)
    countries = {}
    with urllib.request.urlopen('https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/airports.csv',timeout=90) as f:
        grid = airports(io.StringIO(f.read().decode('utf-8-sig')),countries)
    if sum(map(len,grid.values())) < 5000:
        raise ValueError('Incomplete airport index')
    for day in (end,end-dt.timedelta(days=1)):
        name = str(day)
        if name in days:
            continue
        # Re-read just the previous archive, never persist aircraft IDs.
        midnight = dt.datetime.combine(day,dt.time(),tzinfo=dt.timezone.utc).timestamp()
        tails = {}
        with tempfile.TemporaryFile() as prev:
            previous_tag = fetch(day-dt.timedelta(days=1),prev)
            scan(prev,grid,midnight,tails,True)
        with tempfile.TemporaryFile() as tmp:
            tag = fetch(day,tmp)
            cargo = {}
            days[name],counts = scan(tmp,grid,midnight,tails,cargo=cargo)
            screened[name] = dict(version=freighters.VERSION, routes=cargo,
                                  traces={k:counts[k] for k in ('screened_traces','labelled_traces','freighter_traces')})
        overnight += counts['overnight']
        print(tag,dict(counts),flush=True)
        write(name+'.json.gz',dict(source=SOURCE,license=LICENSE,tag=tag,previous_tag=previous_tag,counts=counts,routes=days[name],freighter=screened[name]))
    result = candidates(days)
    status = dict(source=SOURCE,license=LICENSE,review_only=True,days=sorted(days),
                  freighter=freighters.report(screened,candidates),
                  observations=sum(len(g) for d in days.values() for g in d.values()),
                  candidates=len(result),by_type=Counter(k.split('-')[-1] for k in result))
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:
            f.write(summary(days,result,overnight,countries))
    print(status,flush=True)
    Path('status.json').write_text(json.dumps(status,indent=2)+'\n')
    write('routes.json.gz',dict(**status,routes=result))


if __name__=='__main__':
    main()
