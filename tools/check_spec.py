"""Specification consistency checks only; does not execute application."""
import json
from pathlib import Path
root=Path(__file__).resolve().parents[1]
load=lambda n:json.loads((root/n).read_text(encoding='utf-8'))
manifest=load('docs/agents/manifest.json'); seen=set()
for a in manifest:
    assert a['id'] not in seen and set(a['depends_on']) <= seen, a
    assert len(list((root/'docs'/'agents').glob(a['id']+'-*.md')))==1
    seen.add(a['id'])
for path in sorted((root/'fixtures').glob('*.json')):
    if path.name=='snapshot.json': continue
    s=json.loads(path.read_text()); ids={z['id'] for z in s['zones']}
    assert len(ids)==len(s['zones']) and s['dt_s']==900
    assert [w['tick'] for w in s['weather']]==list(range(s['steps']))
    for e in s['edges']: assert e['a'] in ids and e['b'] in ids and e['a']!=e['b']
    for a in s['occupants']:
        end=0
        for x in a['schedule']:
            assert x['zone_id'] in ids and end<=x['start_tick']<x['end_tick']<=s['steps']; end=x['end_tick']
    for f in s['faults']: assert f['start_tick']+f['duration_ticks']<=s['steps']
    print('PASS',path.name)
print('PASS agent dependency DAG:',len(seen),'agents')
print('Specification checks only; application tests not run.')
