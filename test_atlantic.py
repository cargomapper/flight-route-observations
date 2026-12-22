import unittest,io
from atlantic import process,index,report
grid=index(io.StringIO('iata_code,type,latitude_deg,longitude_deg,continent,elevation_ft\nAAA,large_airport,30,-10,EU,100\nBBB,large_airport,30,-70,NA,100\nCCC,large_airport,-10,-40,SA,100\n'))
def flight(south=False):
    return [[120*i,30-40*i/180 if south else 30,-10-(30 if south else 60)*i/180,'ground' if i in (0,180) else 35000,500,270,0] for i in range(181)]
def run(rows,carry=None,start=0):
    return list(process(dict(t='B744',timestamp=start,trace=rows),grid,[] if carry is None else carry,start))
class Atlantic(unittest.TestCase):
    def test_regions(self):
        for south,region in [(False,'NA'),(True,'SA')]:
            k,r=run(flight(south))[0]
            self.assertEqual(r['region'],region)
            self.assertTrue(r['complete'])
            self.assertTrue(report({'a':{k:[r,r]},'b':{k:[r]}})['routes'][k]['qualified'])
    def test_gap(self):
        rows=flight()
        k,r=run(rows[:60]+rows[120:])[0]
        self.assertEqual(len(r['segments']),2)
        self.assertEqual(r['missing_minutes'],122)
        self.assertIsNone(report({'a':{k:[r,r]},'b':{k:[r]}})['routes'][k]['median_nm'])
        rows[60][6]=2
        self.assertFalse(run(rows))
    def test_midnight_gap(self):
        rows=flight()
        first=[[r[0]+75600,*r[1:]] for r in rows[:60]]
        last=[[r[0]-10800,*r[1:]] for r in rows[120:]]
        carry=[]
        self.assertFalse(run(first,carry))
        self.assertFalse(run(last,[],86400))
        self.assertEqual(run(last,carry,86400)[0][1]['missing_minutes'],122)
    def test_stop(self):
        rows=flight()
        rows[90][3]='ground'
        self.assertFalse(run(rows))

    def test_prefer_touchdown(self):
        rows=flight()
        rows.insert(-1,[21595,30,-69.99,300,150,270,0])
        self.assertTrue(run(rows)[0][1]['complete'])
        self.assertFalse(run(rows[:-1])[0][1]['complete'])

    def test_quarantine_and_elapsed(self):
        rows=flight()
        k,r=run(rows[:60]+rows[120:])[0]
        self.assertFalse(report({'a':{k:[dict(r,ground=False)]}})['routes'])
        self.assertIsNone(report({'a':{k:[r,r,r]}})['routes'][k]['elapsed_minutes'])
        v=report({'a':{k:[r,r]},'b':{k:[r,dict(r,minutes=700)]}})['routes'][k]
        self.assertEqual(v['elapsed_minutes'],360)
        self.assertEqual(v['elapsed_samples'],3)
        self.assertIsNone(v['median_nm'])
        self.assertFalse(v['qualified'])
