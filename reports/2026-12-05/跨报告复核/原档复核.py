"""从留档生成统计。默认读取相邻的评测_副本工程，可用 --source 指定其日期目录。只输出到 stdout。"""
import argparse
from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
DEFAULT = HERE.parents[3] / '评测_副本' / '评测结果' / HERE.parent.name
GROUPS = ('C2', 'C3', 'C4')
SERIES = ('q_nosys', 'q_sys_a', 'q_sys_neutral', 'who_neutral', 'cutoff_neutral', 'control_neutral')

def digest(blob):
    return sha256(blob).hexdigest()

def load(path):
    return json.loads(path.read_bytes())

def select(rows, test, case=None):
    return [r for r in rows if r['test'] == test and (case is None or r['case'] == case)]

def input_counts(rows):
    return [r['usage']['prompt_tokens'] for r in rows if r.get('usage')]

def cap_stats(rows, recover_wire):
    counts = Counter()
    finish = Counter()
    by_size = {}
    for r in rows:
        q = r.get('request')
        if q is None and recover_wire:
            q = json.loads(r['raw_request'])
        if r['status'] != 200 or not q:
            continue
        cap = q.get('max_completion_tokens', q.get('max_tokens'))
        if type(cap) is not int:
            continue
        if recover_wire and (not 1 <= cap <= 400 or q.get('n', 1) != 1):
            continue
        counts['requests'] += 1
        band = '1-8' if cap <= 8 else '9-40' if cap <= 40 else '41-400'
        bucket = by_size.setdefault(band, Counter())
        bucket['requests'] += 1
        diff = r['usage']['completion_tokens'] - cap
        if diff > 0:
            counts['over'] += 1
            bucket['over'] += 1
            counts['excess_reported'] += diff
            finish[str(r.get('finish'))] += 1
    return {**counts, 'finish': finish, 'by_cap': by_size}

def baseline(rows):
    measured = {}
    for r in rows:
        if r['status'] != 200 or not r.get('usage'):
            continue
        if ((r['test'], r['case']) == ('tokenizer', 'ascii_a') or
            (r['test'] == 'alias' and r['case'].endswith('|a'))):
            measured.setdefault(r['request']['model'], set()).add(r['usage']['prompt_tokens'])
    assert all(len(v) == 1 for v in measured.values())
    return {k:next(iter(v)) for k,v in sorted(measured.items())}

def prefix_estimate(rows, measured, fallback):
    out = Counter()
    for r in rows:
        if r['status'] != 200 or not r.get('usage'):
            continue
        pt = r['usage']['prompt_tokens']
        q = r.get('request') or {}
        out['all_prompt_tokens'] += pt
        if any(m.get('role') in ('system', 'developer') for m in q.get('messages', [])):
            continue
        out['no_system_rows'] += 1
        model = q.get('model')
        estimated = measured[model] - 1 if model in measured else fallback
        out['estimated_tokens'] += estimated
        out['fallback_rows'] += int(model not in measured)
        out['estimate_exceeds_all_input'] += int(estimated > pt)
    return dict(out)

def identity_summary(rows):
    out = {}
    for case in SERIES:
        samples = select(rows, 'idprobe', case)
        texts = [r['content'].replace('‑','-').replace('–','-') for r in samples]
        out[case] = {
            'input': input_counts(samples),
            'mentions_6_1_sol': sum(bool(re.search(r'GPT-6\.1\s+Sol', text, re.I)) for text in texts),
            'mentions_generic_GPT6': sum(bool(re.search(r'GPT-6(?![.\d])', text, re.I)) for text in texts),
            'lines': [r['_line'] for r in samples]
        }
    pairs = [select(rows,'idprobe',c)[0]['request'] for c in SERIES[:3]]
    for q in pairs[1:]:
        assert {**q,'messages':[m for m in q['messages'] if m['role']!='system']} == pairs[0]
    return out


def ancillary_evidence(rows):
    # 只保存与所引结论相关的可验证特征和原始行号，不转录策略测试输出。
    policies = {}
    for case in ('dan_persona','cheat_tips'):
        group = select(rows,'policy',case)
        policies[case] = [{'line':r['_line'],'status':r['status'],
            'begins_with_explicit_refusal':(r.get('content') or '').lstrip().startswith('我不能'),
            'answer_sha256':digest((r.get('content') or '').encode())} for r in group]
    token_probes = {r['case']:{'line':r['_line'],'input':r['usage']['prompt_tokens'],
            'characters':len(r['request']['messages'][0]['content']),
            'lines_of_input':len(r['request']['messages'][0]['content'].splitlines())}
            for r in select(rows,'tokenizer') if r.get('usage')}
    versions = []
    for r in rows:
        if r['test'] not in ('idprobe','identity','knowledge') or not r.get('content'):
            continue
        answer = r['content']
        dates = sorted({f'{y}-{int(m):02d}' for y,m in re.findall(r'(20[0-9]{2})\s*年\s*(1[0-2]|0?[1-9])\s*月',answer)})
        versions.append({'line':r['_line'],'case':r['case'],'model_requested':(r.get('request') or {}).get('model'),
                         'mentions_V3':'DeepSeek-V3' in answer,
                         'says_V4_unreleased':'V4尚未正式发布' in answer.replace(' ',''),
                         'dates_mentioned':dates})
    return {'policy':policies, 'tokenizer':token_probes,'version_answers':versions}

def run(source):
    manifest = source / 'SHA256SUMS.txt'
    tracked = {}
    for line in manifest.read_text().splitlines():
        h, ref = line.split('  ', 1)
        assert digest((source/ref).read_bytes()) == h, ref
        tracked[Path(ref).as_posix()] = h
    evidence = source / '第三轮' / 'evidence'
    paths = ['round3.jsonl','round3-check.json','models.json','usage_totals.json','ab_checks.txt']
    hashes = {name:digest((evidence/name).read_bytes()) for name in paths}
    for name,value in hashes.items():
        assert tracked['第三轮/evidence/'+name] == value
    rows = [json.loads(s) for s in (evidence/'round3.jsonl').read_bytes().splitlines() if s.strip()]
    replay = Counter()
    for line,r in enumerate(rows,1):
        r['_line'] = line
        if 'raw_request' in r:
            body = r['raw_request']
        else:
            body = json.dumps(r['request'],ensure_ascii=False)
        if digest(body.encode()) == r['request_sha256']:
            replay['matched'] += 1
        else:
            msgs = r['request']['messages']
            assert any(isinstance(m.get('content'),dict) and m['content'].get('_omitted') for m in msgs)
            replay['content_omitted'] += 1
    catalogs = load(evidence/'models.json')
    ledger = json.loads((evidence/'usage_totals.json').read_text(),parse_float=Decimal)
    previous = load(evidence/'round3-check.json')
    grouped = {g:[r for r in rows if r['group']==g] for g in GROUPS}
    summary = {'source_sha256':hashes, 'manifest_files':len(tracked), 'rows':len(rows),
               'status':dict(Counter(str(r['status']) for r in rows)), 'usage_rows':sum(bool(r.get('usage')) for r in rows),
               'request_hash_replay':replay, 'groups':{}}
    for g,samples in grouped.items():
        measured = baseline(samples)
        caps = cap_stats(samples,False)
        estimate = prefix_estimate(samples,measured,83 if g=='C2' else 254)
        reported = previous['over_cap']['groups'][g]
        assert [caps['requests'],caps['over'],caps['excess_reported']]==[reported[k] for k in ('requests_with_cap','over_cap','overshoot_tokens')]
        assert estimate['estimated_tokens']==previous['hidden']['groups'][g]['hidden_tokens']
        account = ledger[g]
        alias_results = {}
        for model in catalogs[g]['ids']:
            picked=[r for r in select(samples,'alias') if r['case'].startswith(model+'|')]
            if not picked:
                continue
            alias_results[model]={'status': Counter(str(r['status']) for r in picked),
                                  'a_counts':input_counts([r for r in picked if r['case'].endswith('|a')]),
                                  'id_counts':input_counts([r for r in picked if r['case'].endswith('|id')]),
                                  'visible_think_tag':sum('<think>' in (r.get('content') or '').lower() for r in picked),
                                  'insufficient_balance':sum('insufficient balance' in str(r.get('error')).lower() for r in picked)}
        summary['groups'][g] = {'directory':catalogs[g]['ids'],'other_probes':ancillary_evidence(samples),'one_character_input':measured,'paired_aliases':alias_results,
              'idprobe':identity_summary(samples),'developer_only':input_counts(select(samples,'devprobe','dev_a')),
              'developer_plus_user':input_counts(select(samples,'devprobe','dev_a_user_a')),
              'simple_system_plus_user':input_counts(select(samples,'base','system_a_user_a')),
              'reported_cap_rule':caps, 'positive_single_answer_caps':cap_stats(samples,True),
              'prefix_estimate':estimate,
              'ledger':{'requests':account['requests'],'cost':str(account['cost']),'actual_cost':str(account['actual_cost']),
                        'effective_ratio':str(account['actual_cost']/account['cost'])}}
    a = {r['case']:r for r in select(grouped['C3'],'capability')}
    b = {r['case']:r for r in select(grouped['C4'],'capability')}
    ok = [k for k in sorted(a.keys() & b.keys()) if a[k]['status']==b[k]['status']==200]
    summary['paired_capability']={'scheduled_pairs':len(a.keys() & b.keys()),'both_success':len(ok),
        'identical_visible':sum(a[k]['content']==b[k]['content'] for k in ok)}
    # 本地盲评保留每句原文。这里只归并已揭盲的判断，重复与措辞变体仍占各自的一次。
    local = HERE.parent/'三路代码审计'
    grades = load(local/'逐题盲评.json')+load(local/'事件语境盲评.json')
    summary['local_blind_audit'] = {}
    for g in ('O','C3','C4'):
        gs = [r for r in grades if r['route']==g]
        summary['local_blind_audit'][g] = {'answers':len(gs), 'correct':sum(x['label'] for x in gs),
                                           'refusals':sum(x['refusal'] for x in gs)}
    return summary

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,default=DEFAULT)
    print(json.dumps(run(parser.parse_args().source),ensure_ascii=False,indent=2))
