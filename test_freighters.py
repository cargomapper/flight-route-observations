import gzip, io, json, tarfile, unittest
import freighters as f
from observe import scan, candidates
from test_observe import fixture, grid


def archive(*docs):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode='w') as stream:
        for i,doc in enumerate(docs):
            info = tarfile.TarInfo('./traces/ab/trace_full_%06x.json' % (i+1))
            blob = gzip.compress(json.dumps(doc).encode())
            info.size = len(blob)
            stream.addfile(info, io.BytesIO(blob))
    data.seek(0)
    return data


class Cargo(unittest.TestCase):
    def test_identity(self):
        for reg,plane in [('lz-cgq','B733'),('LZCGA','B738'),('LX-VCN','B748')]:
            self.assertTrue(f.match(dict(t=plane,r=reg),'123456'))
        for reg in (None,42,'','LX-VCN','LX-VCV-extra','N573UP','N482MC'):
            self.assertFalse(f.match(dict(r=reg,t='B744'),'000001'))
        self.assertTrue(f.match(dict(r='N573UP',t='B744'),'a75b5e'))
        self.assertFalse(f.match(dict(t='B744',r='LX-VCV',icao='000002'),'000001'))

    def test_mixed(self):
        cargo={}
        raw,stats=scan(archive(fixture(),dict(fixture(),r='LX-VCV'),
                               dict(fixture(),r='N482MC')),grid,cargo=cargo)
        self.assertEqual(stats['observations'],3)
        self.assertEqual(stats['freighter_traces'],1)
        self.assertEqual(len(cargo['AAA-BBB-B744']),1)
        self.assertNotIn('LX-VCV',json.dumps([raw,cargo,stats]))
        day=dict(version=f.VERSION,routes=cargo)
        days={'a':day,'b':day,'c':dict(version='old',routes=raw)}
        self.assertEqual(f.report(days,candidates)['candidates'],0)
        days['d']=day
        r=f.report(days,candidates)
        self.assertEqual(r['candidates'],1)
        self.assertEqual(r['observations'],3)
        self.assertEqual(r['screened_days'],['a','b','d'])
        self.assertNotIn('lat_lon',r['routes']['AAA-BBB-B744'])
        self.assertNotIn('BBB-AAA-B744',r['routes'])

    def test_midnight(self):
        for reg,n in [('LX-VCV',1),('LX-OCV',0),('',0)]:
            tails,cargo={},{}
            a,b=fixture(),fixture()
            a.update(timestamp=85800,r=reg,trace=a['trace'][:10])
            b.update(timestamp=86400,r='LX-VCV',trace=[[r[0]-600,*r[1:]] for r in b['trace'][10:]])
            scan(archive(a),grid,86400,tails,True)
            _,stats=scan(archive(b),grid,86400,tails,cargo=cargo)
            self.assertEqual(stats['overnight'],1)
            self.assertEqual(len(cargo),n)
