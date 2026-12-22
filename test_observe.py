import io, gzip, json, tarfile, unittest
from observe import airports, legs, scan, candidates, measure

grid = airports(io.StringIO('iata_code,type,latitude_deg,longitude_deg\nAAA,large_airport,0,0\nBBB,large_airport,0,2\n'))

def fixture():
    return dict(t='B744', trace=[[i*60,0,(1.93 if i==19 else i/10),'ground' if i in (0,20) else 12000,360,90,0] for i in range(21)])

class Test(unittest.TestCase):
    def test_archive(self):
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf,mode='w') as tar:
            info = tarfile.TarInfo('./traces/ab/trace_full_abcdef.json')
            data = gzip.compress(json.dumps(fixture()).encode())
            info.size = len(data)
            tar.addfile(info,io.BytesIO(data))
        buf.seek(0)
        groups,stats = scan(buf,grid)
        self.assertEqual(stats['observations'],1)
        self.assertEqual(groups['AAA-BBB-B744'][0][:2],[120.1,20.0])

    def test_discontinuities(self):
        for index,value in [(0,1100),(1,47),(6,1),(6,2),(3,'ground')]:
            d = fixture()
            d['trace'][10][index] = value
            self.assertFalse(list(legs(d,grid)))
        for i in (0,-1):
            d = fixture()
            d['trace'].pop(i)
            self.assertFalse(list(legs(d,grid)))
        self.assertIsNone(measure([(i*301,0,i*.4) for i in range(10)]))

    def test_evidence(self):
        key,s = next(legs(fixture(),grid))
        days = {'1':{key:[s,s,s]}}
        self.assertFalse(candidates(days))
        days['2'] = {'BBB-AAA-B744':[s],'AAA-BBB-B748':[s],key:[[250,20,[]],[120,90,[]]]}
        self.assertFalse(candidates(days))
        days['2'][key].append(s)
        self.assertEqual(candidates(days)[key]['samples'],4)
