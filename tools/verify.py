"""Recompute release metrics using public records only. No network or credentials."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / 'reports/2026-12-05'

def load(path):
    return json.loads(path.read_bytes())

def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line]

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def cap_counts(samples, strict):
    eligible = []
    for r in samples:
        c = r['limit']
        if r['http'] != 200 or type(c) is not int:
            continue
        if strict:
            if c < 1 or c > 400 or r['choice_count_requested'] != 1:
                continue
        elif not r['stored_request_object']:
            continue
        eligible.append(r)
    over = [r for r in eligible if r['completion_tokens'] > r['limit']]
    return {'requests':len(eligible),'over':len(over),
            'excess_reported':sum(r['completion_tokens']-r['limit'] for r in over),
            'finish':dict(Counter(str(r['finish']) for r in over))}

def metrics():
    data = rows(ROOT/'evidence/independent-metrics.jsonl')
    ref = load(REPORTS/'跨报告复核/复核结果.json')
    assert list(range(1,len(data)+1)) == [r['line'] for r in data]
    assert ref['rows'] == len(data) == 621
    assert Counter(str(r['http']) for r in data) == ref['status']
    grades = load(REPORTS/'三路代码审计/逐题盲评.json')+load(REPORTS/'三路代码审计/事件语境盲评.json')
    result = {'record_count':len(data),'groups':{},'blind_audit':{}}
    for group in ('C2','C3','C4'):
        samples = [r for r in data if r['group']==group]
        original, single = cap_counts(samples,False), cap_counts(samples,True)
        published = ref['groups'][group]
        for observed,key in [(original,'reported_cap_rule'),(single,'positive_single_answer_caps')]:
            assert all(published[key][k]==v for k,v in observed.items()),(group,key)
        base = {}
        for r in samples:
            if r['http']==200 and ((r['test'],r['case'])==('tokenizer','ascii_a') or
                                    (r['test']=='alias' and r['case'].endswith('|a'))):
                base.setdefault(r['model'],set()).add(r['prompt_tokens'])
        assert {k:list(v) for k,v in base.items()}=={k:[v] for k,v in published['one_character_input'].items()}
        estimated = count = total = impossible = 0
        for r in samples:
            if r['http']!=200 or r['prompt_tokens'] is None:
                continue
            total += r['prompt_tokens']
            if r['stored_request_object'] and r['system_or_developer']:
                continue
            fallback = 83 if group=='C2' else 254
            n = next(iter(base[r['model']]))-1 if r['stored_request_object'] and r['model'] in base else fallback
            estimated += n
            impossible += n>r['prompt_tokens']
            count += 1
        e = published['prefix_estimate']
        assert [total,estimated,count,impossible]==[e[k] for k in ('all_prompt_tokens','estimated_tokens','no_system_rows','estimate_exceeds_all_input')]
        for case,entry in published['idprobe'].items():
            chosen = [x for x in samples if x['test']=='idprobe' and x['case']==case]
            assert [x['prompt_tokens'] for x in chosen]==entry['input']
            assert sum(x['mentions_gpt_61_sol'] for x in chosen)==entry['mentions_6_1_sol']
            assert sum(x['mentions_generic_gpt6'] for x in chosen)==entry['mentions_generic_GPT6']
        result['groups'][group] = {'original_cap_rule':original,'single_answer_rule':single,'estimated_prefix':estimated,'input':total}
    for group in ('O','C3','C4'):
        g=[r for r in grades if r['route']==group]
        result['blind_audit'][group]={'answers':len(g),'correct':sum(x['label'] for x in g),'refusals':sum(x['refusal'] for x in g)}
    assert result['blind_audit']==ref['local_blind_audit']
    return result

def verify_manifest():
    for line in (ROOT/'SHA256SUMS.txt').read_text().splitlines():
        expected,name=line.split('  ',1)
        assert digest(ROOT/name)==expected,name
    for entry in load(ROOT/'evidence/source-map.json')['files']:
        assert digest(ROOT/entry['file'])==entry['release_sha256'],entry['file']

def replay():
    # Some historical checks regenerate a derived JSON. Keep checked-out evidence immutable.
    scripts = ['离线复核.py','工具续评/离线核验.py','三路代码审计/复核.py','三路代码审计/补充复核.py',
               '三路代码审计/核验样例.py','三路代码审计/真实工具/判分复核.py','行为与计费反证/字段复核.py',
               '行为与计费反证/盲题复核.py','行为与计费反证/复算既有证据.py','行为与计费反证/账单复核.py']
    with tempfile.TemporaryDirectory() as temp:
        copied=Path(temp)/'reports';shutil.copytree(REPORTS,copied)
        for script in scripts:
            proc=subprocess.run([sys.executable,str(copied/script)],capture_output=True,text=True)
            if proc.returncode:
                raise RuntimeError(f'{script}\n{proc.stderr}')
    return len(scripts)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--metrics-only',action='store_true')
    args=parser.parse_args()
    if not args.metrics_only:
        verify_manifest()
        print(f'{replay()} offline replay checks passed.')
    print(json.dumps(metrics(),indent=2,ensure_ascii=False))
