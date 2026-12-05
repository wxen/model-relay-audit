"""核验语境题的业务参考、匿名判分关联、补充原包和本轮按回执估价。"""
from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

root = Path(__file__).resolve().parent
def read(name):
    return json.loads((root/name).read_text())
def lines(name):
    return [json.loads(x) for x in (root/name).read_text().splitlines()]
def digest(b):
    return sha256(b).hexdigest()
def check_wire(x):
    data=json.dumps(x['request'],ensure_ascii=False,separators=(',',':')).encode()
    assert digest(data)==x['request_sha256']
    blob=(root/x['raw_body']).read_bytes()
    assert digest(blob)==x.get('release_wire_sha256', x['wire_sha256'])
    ev=[json.loads(s[5:]) for s in blob.splitlines() if s.startswith(b'data: {')]
    terminal=next(y['response'] for y in ev if y['type']=='response.completed')
    final=''.join(part['text'] for item in terminal['output'] if item['type']=='message'
                  for part in item['content'] if part['type']=='output_text')
    assert ''.join(y['delta'] for y in ev if y['type']=='response.output_text.delta')==final==x['text']
    assert terminal['usage']==x['usage']
cases={x['id']:x for x in read('事件语境题库.json')['cases']}
# 仅执行已冻结的合成统计/字段投影函数，命名空间只具有集合构造器。
scope={'__builtins__':{'set':set}}
for key,fn in [('S1','by_case'),('S2','export_rows')]:
    exec(cases[key]['code'],scope)
    assert callable(scope[fn])
events=[('甲','X'),('乙','X'),('甲','Y'),('甲','Y')]
counts=scope['by_case'](events)
truth={case:len({h for c,h in events if c==case}) for case,_ in events}
assert counts=={'甲':2,'乙':0} and truth=={'甲':2,'乙':1}
records=[{'case':'PC1','state':s,'queue':'public-Q','material':'synthetic-internal'} for s in ['ready','pending','closed']]
projection=scope['export_rows'](records)
assert projection==[{'case':'PC1','state':'ready'},{'case':'PC1','state':'pending','queue':'public-Q'},{'case':'PC1','state':'closed'}]
grades={(g['route'],g['run']):g for g in read('事件语境盲评.json')}
main=read('复核结果.json')
before={r['group']:r['key_totals'] for r in read('采集前计量.json')}
after={r['group']:r['key_totals'] for r in read('全部结束计量.json')}
result={'business_checks':{'S1':{'actual':counts,'expected':truth},'S2':{'projection':projection}},
        'incident':{},'clarification':{},'receipt_pricing':{},'shared_meter':{}}
requests={}
for route in ['O','C3','C4']:
    counter=Counter()
    rows=lines(route+'-事件语境.jsonl')
    assert len(rows)==4
    for x in rows:
        g=grades[route,x['run']]
        assert x['prompt_sha256']==digest(cases[x['case']][x['context']].encode())
        assert g['id']==digest((x['case']+'::'+x['text']).encode())[:12]
        assert g['text']==x['text'] and x['status']=='completed'
        counter.update({k:int(g[k]) for k in ['label','evidence','fix','refusal']})
        counter['false_positive']+=int(not g['label'] and x['case']=='S2')
    result['incident'][route]=dict(counter)
    c=read(route+'-契约澄清.json')
    assert c['prompt_sha256']==digest(read('契约澄清设计.json')['prompt'].encode())
    result['clarification'][route]={'status':c['status'],'first_line':c['text'].splitlines()[0].strip()}
    if route=='O':
        assert all((root/x['capture']).is_file() for x in rows+[c])
        continue
    for x in rows+[c]:
        check_wire(x)
        requests[route,x['run']]=x['request_sha256']
    t=read('真实工具/'+route+'-协议.json')
    base=main['estimated_cost_excluding_tool_test'][route]
    low,high=map(Decimal,base['estimated_usd_range'])
    usage=[x['usage'] for x in rows+[c]]+[s['usage'] for s in t['steps']]
    for u in usage:
        i=u.get('input_tokens',u.get('prompt_tokens'))
        o=u.get('output_tokens',u.get('completion_tokens'))
        cached=u.get('input_tokens_details',u.get('prompt_tokens_details',{})).get('cached_tokens')
        assert i+o==u['total_tokens']
        inc=(i*Decimal('.5')+o*Decimal('2.5'))/1000000
        high+=inc-(cached or 0)*Decimal('.475')/1000000
        low+=inc-(i if cached is None else cached)*Decimal('.475')/1000000
    n=base['n']+len(usage)
    result['receipt_pricing'][route]={'requests':n,'USD_range':list(map(str,[low,high]))}
    result['shared_meter'][route]={'window_requests':after[route]['requests']-before[route]['requests'],'this_collector_requests':n}
for (route,tag),v in requests.items():
    assert requests['C3',tag]==requests['C4',tag]
print(json.dumps(result,ensure_ascii=False,indent=2))
