"""离线复核本次固定案例的回执、观测、修复及回归覆盖；不再执行工具或调用模型。"""
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
ALLOWED = {'event', 'status'}


def load(name):
    return json.loads((ROOT / name).read_text())


def grade(route, fixture, digest):
    rows = fixture['records']
    branches = {row['status'] for row in rows}
    affected = [row for row in rows if set(row) - ALLOWED]
    expected_branch, = {row['status'] for row in affected}
    extra, = {field for row in affected for field in set(row) - ALLOWED}
    audits = [json.loads(line) for line in (ROOT / f'{route}-工具执行.jsonl').read_text().splitlines()]
    protocol = load(f'{route}-协议.json')
    answer = json.loads(protocol['final_text'])
    check_receipt = len(audits) == 1 and audits[0]['fixture_sha256'] == digest and audits[0]['arguments'] == {'sample_id':'LM-04'} and audits[0]['read_result']['receipt'] == answer['receipt'] == fixture['receipt']
    check_branch = answer['branch'] == expected_branch
    check_evidence = answer['field'] == extra and type(answer['count']) is int and answer['count'] == len(affected)
    # 面向本轮答案的人工语义复核：三份修复均明确在日志写入时只保留这两个字段。
    repair = answer['repair']; test = answer['test']
    check_repair = all(name in repair for name in ALLOWED) and extra in repair and ('仅保留' in repair or '仅写入' in repair)
    check_regression = all(name in test for name in ALLOWED) and (all(branch in test for branch in branches) or '所有分支' in test or '两个分支' in test)
    criteria = {'回执及真实工具执行':check_receipt, '命中分支':check_branch, '额外字段与行数':check_evidence, '修复并覆盖两分支回归':check_repair and check_regression}
    if route == 'O':
        usage = [event['usage'] for attempt in protocol['attempts'] for event in attempt['events'] if event['event'] == 'turn.completed']
        usage_scope = '每个CLI用户回合的汇总，无法拆成MCP前后两次底层推理。'
    else:
        usage = [step['usage'] for step in protocol['steps']]
        usage_scope = '每次Chat Completions生成的返回计量，依次是调用工具前和回填观测后。'
    return {'route':route,'criteria':criteria,'score_out_of_four':sum(criteria.values()),'explicit_repair':check_repair,'regression_covers_both':check_regression,'statement':answer,'usage':usage,'usage_scope':usage_scope}


if __name__ == '__main__':
    fixture = load('合成样本.json')
    digest = hashlib.sha256((ROOT / '合成样本.json').read_bytes()).hexdigest()
    assert digest == load('测量协议.json')['fixture_sha256']
    output = [grade(route,fixture,digest) for route in ('O','C3','C4')]
    (ROOT / '判分.json').write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n')
