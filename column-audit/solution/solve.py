"""Construct forecasts and common, non-anticipating rules only from the public snapshot."""
import csv,json
from pathlib import Path
from model import predict
from policy import policies

def solve(data):
    f=predict(data)
    saved={}
    answer={}
    for r in csv.DictReader((data/'settings.csv').open(encoding='utf8')):
        if r['set']!='test':continue
        key=tuple(r[s] for s in ('VOC','T_K','P_MPa','feed_cm3_min'))
        run=r['run']
        if key in saved:
            assert f[run]==saved[key]
            continue
        saved[key]=f[run]
        answer[run]={'curve':f[run],'trees':policies(f[run])}
    assert len(answer)==26
    return answer

if __name__=='__main__':
    out=Path('/app/output')
    out.mkdir(exist_ok=True,parents=True)
    (out/'answer.json').write_text(json.dumps(solve(Path('/app/data')),allow_nan=False,separators=(',',':'))+'\n')
    print('26 condition-level predictions and 52 intervention rules')
