"""Global GFS wind snapshots. No client data. Grid is for estimates only."""
import base64, json, time, subprocess, sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
import numpy as np
import eccodes as ec

levels = [200,250,300,400,500]

def fetch(url, byte_range=None):
    cmd = ['curl','-fsSL','--proto','=https','--max-time','45','--retry','1','--max-filesize','18000000']
    if byte_range:
        cmd += ['--range',byte_range]
    return subprocess.check_output(cmd+[url],timeout=100)

def mirror(path):
    url = 'https://noaa-gfs-pds.s3.amazonaws.com/'+path.replace('1p00','0p25')
    lines = [r.split(':') for r in fetch(url+'.idx').decode().splitlines()]
    result = []
    for row,nxt in zip(lines,lines[1:]):
        if row[3] in ('UGRD','VGRD') and row[4] in [f'{n} mb' for n in levels]:
            a,b = int(row[1]),int(nxt[1])
            msg = fetch(url,f'{a}-{b-1}')
            if len(msg)!=b-a: raise ValueError('incomplete range')
            result.append(msg)
    if len(result)!=10: raise ValueError('missing wind fields')
    return b''.join(result)

def grid(raw, cycle, step):
    valid = cycle+timedelta(hours=step)
    fields = {}
    while raw:
        size = int.from_bytes(raw[8:16],'big')
        if not 16<size<=len(raw) or raw[:4]!=b'GRIB' or raw[size-4:size]!=b'7777':
            raise ValueError('invalid GRIB')
        m = ec.codes_new_from_message(raw[:size])
        raw = raw[size:]
        try:
            def read(name): return ec.codes_get(m,name)
            stride = {360:1,1440:4}[read('Ni')]
            expected = dict(dataDate=int(cycle.strftime('%Y%m%d')),dataTime=cycle.hour*100,
                validityDate=int(valid.strftime('%Y%m%d')),validityTime=valid.hour*100,
                Nj=180*stride+1,scanningMode=0,numberOfMissing=0,units='m s**-1',
                typeOfLevel='isobaricInhPa',latitudeOfFirstGridPointInDegrees=90,
                longitudeOfFirstGridPointInDegrees=0,latitudeOfLastGridPointInDegrees=-90,
                longitudeOfLastGridPointInDegrees=360-1/stride)
            if any(read(k)!=v for k,v in expected.items()): raise ValueError('unexpected grid')
            values = ec.codes_get_values(m).reshape(read('Nj'),read('Ni'))[::stride,::stride]
            if not np.isfinite(values).all() or np.abs(values).max()>=127: raise ValueError('invalid wind')
            fields[read('level'),read('shortName')] = np.rint(values).astype('i1')
        finally: ec.codes_release(m)
    return base64.b64encode(np.stack([fields[l,k] for l in levels for k in ('u','v')]).tobytes()).decode()

def generate(cycle):
    folder = cycle.strftime('gfs.%Y%m%d/%H/atmos')
    data = dict(issue=int(cycle.timestamp())*1000,steps={},sources={})
    for step in range(6,31,3):
        file = f'gfs.t{cycle.hour:02}z.pgrb2.1p00.f{step:03}'
        url = 'https://nomads.ncep.noaa.gov/cgi-bin/filter_gfs_1p00.pl?file='+file+'&dir=%2F'+folder.replace('/','%2F')+'&var_UGRD=on&var_VGRD=on'+''.join(f'&lev_{l}_mb=on' for l in levels)
        try:
            data['steps'][step] = grid(fetch(url),cycle,step)
            data['sources'][step] = 'NOMADS'
        except Exception as exc:
            print('Trying AWS mirror',step,type(exc).__name__,flush=True)
            data['steps'][step] = grid(mirror(folder+'/'+file),cycle,step)
            data['sources'][step] = 'AWS'
        time.sleep(11)
    Path('winds.json').write_text(json.dumps(data,separators=(',',':')))

if __name__=='__main__':
    cycle = datetime.fromtimestamp((int(time.time())//21600-1)*21600,timezone.utc)
    generate(cycle)
