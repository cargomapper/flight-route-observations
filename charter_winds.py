"""Compact global GFS cruise wind grids for 7-day charter estimates.
No customer data. Reuse the planner's validated NOAA reader and its early frames.
The final steps allow for model publication time and flights ending after day 7.
"""
import base64
import json
import struct
import time
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
from forecast import levels, fetch, mirror, grid

def pack(data):
    issue = data['issue']//1000
    if issue % 21600 or issue*1000 != data['issue']:
        raise ValueError('bad GFS issue time')
    cycle = datetime.fromtimestamp(issue, timezone.utc)
    folder = cycle.strftime('gfs.%Y%m%d/%H/atmos')
    header = struct.pack('>4sI8B', b'CMW1', issue, 6, 204, 6, 2, 91, 180, 2, 0)
    out = bytearray(header)
    for step in range(6,205,6):
        encoded = data['steps'].get(str(step))
        if not encoded:
            stamp = f'gfs.t{cycle.hour:02}z.pgrb2.1p00.f{step:03}'
            url = ('https://nomads.ncep.noaa.gov/cgi-bin/filter_gfs_1p00.pl?file='+stamp+
                   '&dir=%2F'+folder.replace('/','%2F')+'&var_UGRD=on&var_VGRD=on'+
                   ''.join(f'&lev_{l}_mb=on' for l in levels))
            try:
                encoded = grid(fetch(url), cycle, step)
            except Exception as exc:
                print('Trying AWS mirror',step,type(exc).__name__,flush=True)
                encoded = grid(mirror(folder+'/'+stamp), cycle, step)
            time.sleep(11)
        raw = np.frombuffer(base64.b64decode(encoded, validate=True), dtype='i1')
        frame = raw.reshape(len(levels), 2, 181, 360)[[levels.index(250),levels.index(300)],:,::2,::2]
        if frame.max() > 126 or frame.min() < -126 or not np.any(frame):
            raise ValueError('invalid wind frame')
        out.extend(frame.tobytes())
    if len(out) != 16+34*4*91*180:
        raise ValueError('incomplete wind series')
    return out

if __name__ == '__main__':
    data = json.loads(Path('winds.json').read_text())
    raw = pack(data)
    Path('charter-v1.bin').write_bytes(raw)
    print('GFS issued', data['issue'], 'bytes', len(raw), 'steps 6..204 at 6h, levels 250/300 hPa')
