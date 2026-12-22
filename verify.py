"""Read back published data and check rolling results against daily evidence."""
from observe import gzip, json, candidates, Path

with gzip.open('published/routes.json.gz','rt') as stream:
    report = json.load(stream)
status = json.loads(Path('published/status.json').read_text())
if status != {k:v for k,v in report.items() if k != 'routes'}:
    raise ValueError('Published metadata mismatch')
days = {}
for day in sorted(status["days"], reverse=True):
    with gzip.open(day+'.json.gz','rt') as stream:
        days[day] = json.load(stream)['routes']
if candidates(days) != report['routes']:
    raise ValueError('Evidence mismatch')
print('Published results verified')
for plane in sorted(status['by_type']):
    keys = sorted(k for k in report['routes'] if k.endswith('-'+plane))
    for start in range(0,len(keys),50):
        print('Candidate keys',*keys[start:start+50])
