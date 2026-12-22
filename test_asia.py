import unittest,collections
from asia import airports,process,report
from bridges import layers,geo,arc
from observe import nm
grid,markets=airports('iata_code,type,latitude_deg,longitude_deg,continent,elevation_ft,iso_country\nHKG,large_airport,30,113,AS,0,HK\nAAA,large_airport,30,-147,NA,0,US\nBBB,large_airport,30,13,EU,0,DE\nCCC,large_airport,30,-146,NA,0,CA\n')
def rows(direction=1):
    return [[120*i,30,(113+direction*i/4+180)%360-180,'ground' if i in (0,400) else 35000,500,0,0] for i in range(401)]
def run(trace,chain=None,cut=0):
    return list(process(dict(t='B744',trace=trace,timestamp=0),grid,markets,[] if chain is None else chain,cut,collections.Counter()))
class TestAsia(unittest.TestCase):
    def test_outbound(self):
        self.assertEqual(run(rows(-1))[0][1]['region'],'Europe')
        self.assertEqual(run(rows())[0][1]['region'],'US')
        self.assertNotIn('CCC',markets)
        r=rows()
        r[200][3]='ground'
        self.assertFalse(run(r))
    def test_gap(self):
        r=rows()
        k,s=run(r[:150]+r[310:])[0]
        self.assertFalse(s['complete'])
        f=layers(report({'a':{k:[s]}}))['features']
        self.assertEqual([x['properties']['kind'] for x in f],['observed','estimated great circle'])
        self.assertGreater(f[1]['properties']['estimated_gap_nm'],0)
        self.assertIsNone(f[0]['properties']['median_nm'])
        for item in f:
            for path in item['geometry']['coordinates']:
                self.assertTrue(all(abs(a[0]-b[0])<=180 for a,b in zip(path,path[1:])))
    def test_midnight(self):
        r=rows()
        for row in r:row[0]+=62400
        state=[]
        run(r,state)
        self.assertTrue(run(r,state,86400)[0][1]['complete'])
        self.assertFalse(run(r,[],86400))
    def test_arc(self):
        a,b=[62,170],[61,-170]
        pts=arc(a,b)
        self.assertAlmostEqual(sum(nm(u,v) for u,v in zip(pts,pts[1:])),nm(a,b),places=3)
        self.assertEqual(len(geo([pts])),2)
