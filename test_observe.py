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

class Overnight(unittest.TestCase):
    def pair(self):
        from overnight import split_at_midnight
        a,b = fixture(),fixture()
        a.update(timestamp=85800,trace=a['trace'][:10])
        b.update(timestamp=86400,trace=[[r[0]-600,*r[1:]] for r in b['trace'][10:]])
        return split_at_midnight(a,86400,True),b

    def test_midnight(self):
        from overnight import join_boundary
        tail,b = self.pair()
        self.assertEqual(list(legs(join_boundary(b,86400,tail),grid)),list(legs(fixture(),grid)))
        self.assertFalse(list(legs(b,grid)))
        for delta in (301,-60,86400):
            self.assertIsNone(join_boundary(dict(b,timestamp=86400+delta),86400,tail))
        b['trace'][0][6]=2
        self.assertIsNone(join_boundary(b,86400,tail))

    def test_midnight_archive(self):
        def archive(doc,id):
            buf=io.BytesIO()
            with tarfile.open(fileobj=buf,mode='w') as tar:
                for name,data in [(id,doc),('123456',dict(fixture(),timestamp=86500))]:
                    info=tarfile.TarInfo('./traces/ab/trace_full_'+name+'.json')
                    blob=gzip.compress(json.dumps(data).encode())
                    info.size=len(blob)
                    tar.addfile(info,io.BytesIO(blob))
            buf.seek(0)
            return buf
        tail,b=self.pair()
        a=dict(t='B744',timestamp=0,trace=tail)
        for id,plane,n in [('abcdef','B744',1),('123abc','B744',0),('abcdef','B748',0)]:
            tails={}
            scan(archive(a,'abcdef'),grid,86400,tails,True)
            groups,c=scan(archive(dict(b,t=plane),id),grid,86400,tails)
            self.assertEqual(c['overnight'],n)
            self.assertEqual(c['observations'],1+n)

    def test_watchlist(self):
        from observe import summary
        k,r=next(legs(fixture(),grid))
        days={'a':{k:[r,r]}}
        self.assertIn('AAA-BBB (2)',summary(days,candidates(days),0))
        days['b']={k:[r]}
        self.assertIn('|AAA-BBB-B744|3|2|',summary(days,candidates(days),1))

    def test_international(self):
        from observe import summary
        _,r=next(legs(fixture(),grid))
        g={'AAA-BBB-B738':[r,r],'BBB-CCC-B738':[r,r]}
        days={'a':g,'b':g}
        report=summary(days,candidates(days),0,dict(AAA='GB',BBB='IE',CCC='IE'))
        self.assertIn('AAA-BBB-B738',report)
        self.assertNotIn('BBB-CCC-B738',report)
