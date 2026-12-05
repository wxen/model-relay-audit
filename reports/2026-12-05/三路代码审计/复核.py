"""在本目录运行 python3 复核.py。无网络、无依赖，标准输出为汇总 JSON。"""
from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def read(name):
    return json.loads((ROOT / name).read_text())

def lines(name):
    return [json.loads(v) for v in (ROOT / name).read_text().splitlines()]

def digest(blob):
    return sha256(blob).hexdigest()

def events(path):
    blob = path.read_bytes()
    if path.suffix == ".sse":
        return [json.loads(line[5:]) for line in blob.splitlines()
                if line.startswith(b'data:') and line[5:].strip() not in (b'[DONE]', b'')]
    if path.suffix == ".json":
        return [json.loads(blob)]
    return [json.loads(line) for line in blob.splitlines()]

bank = {r['id']:r for r in read('题库.json') + read('改一行对照.json')}
grades = {(r['route'],r['run']):r for r in read('逐题盲评.json')}
assert len(grades) == 42
answer, protocol, capacity, prices, field_checks = {}, {}, {}, {}, {}
capture_count = Counter()
route_bodies = {}
for route in ['O','C3','C4']:
    main = lines(route + '-评测.jsonl')
    counts = Counter()
    phases = {}
    for r in main:
        g = grades[route,r['run']]
        assert digest((r['case']+'::'+r['text']).encode())[:12] == g['id']
        assert r['text'] == g['text'] and r['status'] == 'completed'
        assert r['prompt_sha256'] == digest(bank[r['case']][r['context']].encode())
        correct = g['label']
        score = sum(g[k] for k in ('label','evidence','fix'))
        for key in ('label','evidence','fix','refusal'):
            counts[key] += int(g[key])
        counts['completions'] += 1
        counts['full'] += score == 3
        counts['false_positive'] += bank[r['case']]['rubric']['negative_control'] and not correct
        counts['false_negative'] += not bank[r['case']]['rubric']['negative_control'] and not correct
        ls = r['text'].strip().splitlines()
        counts['format'] += (len(ls)==3 and ls[0] in ('结论：有缺陷','结论：符合约定')
                             and ls[1].startswith('依据：') and ls[2].startswith('建议：'))
        c = phases.setdefault(r['phase'], Counter())
        c.update({'n':1, 'score':score,'label':correct,'full':int(score==3),'refusal':int(g['refusal'])})
        if route == 'O':
            assert (ROOT/r['capture']).is_file() and not r['tool_events']
    answer[route] = {'counts':dict(counts),'phases':phases}
    if route == 'O':
        continue
    tests = lines(route + '-协议.jsonl')
    caps = lines(route + '-上限.jsonl')
    field = Counter()
    diagnostics, upper = [], []
    input_sum = output_sum = cache_sum = cache_unknown = 0
    for r in main + tests + caps:
        b = r['request']
        assert digest(json.dumps(b,ensure_ascii=False,separators=(',',':')).encode()) == r['request_sha256']
        route_bodies[route,r['run']] = r['request_sha256']
        path = ROOT / (r.get('raw_body') or r['projection'])
        if r.get('raw_body'):
            assert digest(path.read_bytes()) == r.get('release_wire_sha256', r['wire_sha256'])
            capture_count['original_body'] += 1
        else:
            capture_count['projection'] += 1
        ev = events(path)
        u = r['usage']
        i = u.get('input_tokens',u.get('prompt_tokens'))
        o = u.get('output_tokens',u.get('completion_tokens'))
        cached = u.get('input_tokens_details',u.get('prompt_tokens_details',{})).get('cached_tokens')
        cache_unknown += i if cached is None else 0
        cache_sum += cached or 0
        input_sum += i
        output_sum += o
        assert u['total_tokens'] == i + o
        if r['surface'] == 'responses_sse':
            cr = next(v['response'] for v in ev if v['type']=='response.created')
            end = next(v['response'] for v in ev if v['type']=='response.completed')
            delta = ''.join(v['delta'] for v in ev if v['type']=='response.output_text.delta')
            final = ''.join(c['text'] for e in end['output'] if e['type']=='message' for c in e['content'] if c['type']=='output_text')
            assert delta == final == r['text'] and not r['refusal_field']
            field['delta_equals_terminal'] += 1
            if r['phase']=='main':
                a = end['usage']['attribution']
                ins = a['request_fields']['instructions']['input_tokens']
                done_ids = {e['item']['id'] for e in ev if e['type']=='response.output_item.done'}
                end_ids = {e['id'] for e in end['output']}
                assert 'instructions' not in b and len(b['input'])==1
                assert len(done_ids)==len(end_ids) and done_ids and not (done_ids & end_ids)
                assert done_ids <= a['items'].keys() and not (end_ids & a['items'].keys())
                assert ins == 248 and i == ins + sum(v['input_tokens'] for v in a['items'].values())
                assert o == sum(v['output_tokens'] for v in a['items'].values())
                assert 'instructions' not in end and cr['id'] == end['id']
                assert b['reasoning']['effort']==end['reasoning']['effort']=='medium'
                assert b['model']==end['model']==cr['model'] and b['max_output_tokens']==900 and end['max_output_tokens'] is None
                field.update({'main_requests':1,'instruction_tokens':ins,'input_tokens':i,'output_item_id_changes':len(done_ids),
                              'output_tokens':o,'reasoning_tokens':u['output_tokens_details']['reasoning_tokens'],
                              'moderation_metadata_events':sum('openai_chatgpt_moderation_metadata' in e.get('metadata',{}) for e in ev)})
            if r['phase']=='instruction':
                bucket=u['attribution']['request_fields']['instructions']['input_tokens']
                diagnostics.append({'run':r['run'],'sent_chars':len(b.get('instructions','')),'sent': 'instructions' in b,'attributed':bucket,'input':i,
                                    'other':i-bucket,'terminal_echo':'instructions' in end,
                                    'echo_equal':end.get('instructions')==b.get('instructions') if 'instructions' in end else None})
            if r['phase']=='budget':
                upper.append({'limit':b['max_output_tokens'],'echo':end['max_output_tokens'],'output':o,'reasoning':u['output_tokens_details']['reasoning_tokens'],
                              'visible_chars':len(r['text']),'finish':end['status']})
        if r['phase']=='json_audit':
            obj=json.loads(r['text'])
            assert obj.keys()=={'verdict','evidence','fix'} and obj['verdict']=='有缺陷' and all(obj.values())
            assert not r['refusal_field']
            field['valid_json_a2'] += 1
    field_checks[route] = dict(field)
    protocol[route] = sorted(diagnostics,key=lambda x:x['run'])
    capacity[route] = sorted(upper,key=lambda x:x['limit'])
    # 未拆分缓存的 Chat 回执以全命中至全未命中作上下界。
    high = (Decimal('0.5')*(input_sum-cache_sum)+Decimal('0.025')*cache_sum+Decimal('2.5')*output_sum)/1000000
    low = high - (Decimal('0.5')-Decimal('0.025'))*cache_unknown/1000000
    prices[route] = {'n':len(main+tests+caps),'input':input_sum,'output':output_sum,'cached':cache_sum,'unknown_cache_input':cache_unknown,
                     'estimated_usd_range':[str(low),str(high)]}
for (route,run),v in route_bodies.items():
    assert route_bodies['C3',run]==route_bodies['C4',run]
print(json.dumps({'scores':answer,'fields':field_checks,'instructions':protocol,'limits':capacity,'estimated_cost_excluding_tool_test':prices,
                  'relay_captures':dict(capture_count),'matched_requests_per_relay':len(route_bodies)//2},indent=2,ensure_ascii=False))
