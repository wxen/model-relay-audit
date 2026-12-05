"""生成同题对照用的九道盲题。发送给模型的内容仅取 prompt 字段。"""

import itertools
import json
import random
import sqlite3
from pathlib import Path


SEED = 20261205


def dispatch(rng):
    names = rng.sample(list("ABCDEFGHJKLMNPRSTUVW"), 6)
    a, b, c, d, e, f = names
    lo, mid, hi = sorted(rng.sample(range(1, 10), 3))
    initial = [("入", a, lo), ("入", b, mid), ("入", c, mid)]
    rng.shuffle(initial)
    events = initial + [
        ("改", a, hi), ("入", d, hi), ("取", "", 0),
        ("入", e, hi), ("改", c, hi), ("撤", d, 0), ("取", "", 0),
        ("入", f, rng.choice([lo, mid, hi])), ("改", e, mid),
        ("取", "", 0), ("取", "", 0),
    ]
    # 顺向模拟；保存首次入队的次序，即使随后优先级发生变化。
    waiting = {}
    picked = []
    for step, (verb, name, priority) in enumerate(events):
        if verb == "入":
            waiting[name] = (priority, -step)
        elif verb == "改":
            waiting[name] = (priority, waiting[name][1])
        elif verb == "撤":
            del waiting[name]
        else:
            selected = max(waiting, key=waiting.get)
            picked.append(selected)
            del waiting[selected]

    # 独立回放，在每个取件时刻扫描此前的事件，重建所有候选。
    replay = []
    for step, event in enumerate(events):
        if event[0] != "取":
            continue
        prefix = events[:step]
        candidates = []
        for name in names:
            history = [(i, v, p) for i, (v, n, p) in enumerate(prefix) if n == name]
            if history and history[-1][1] != "撤" and name not in replay:
                candidates.append((-history[-1][2], history[0][0], name))
        replay.append(min(candidates)[2])
    assert picked == replay
    steps = "，".join(v + n + (str(p) if p else "") for v, n, p in events)
    prompt = (
        "一个队列按顺序处理下面的事件。「入K4」为 K 以优先级 4 入队，"
        "「改K2」只把 K 的优先级改为 2，保留最初入队顺序；"
        "「撤K」将 K 移除。「取」移除优先级数值最大的一个，并记下它的字母；"
        "如数值相同，先入队的先取。初始队列为空。\n"
        + steps + "。\n只写依次取出的四个字母，连写，不加空格。"
    )
    return prompt, "".join(picked)


def schedule(rng):
    letters = sorted(rng.sample(list("ABCDEFGHJKLMNOPQRSTUVW"), 6))
    target = tuple(rng.sample(letters, len(letters)))
    orders = list(itertools.permutations(letters))
    # 每条候选约束同时生成自然语言和对应真值函数。
    rules = []
    for x, y in itertools.permutations(letters, 2):
        def add(text, relation):
            test = lambda order, x=x, y=y, f=relation: f(order.index(x), order.index(y))
            if test(target):
                rules.append((text, test))

        add(f"{x} 早于 {y}", lambda i, j: i < j)
        add(f"{y} 紧跟在 {x} 后面", lambda i, j: j == i + 1)
        add(f"{y} 比 {x} 晚两个时段", lambda i, j: j == i + 2)
        if x < y:
            add(f"{x} 和 {y} 不相邻", lambda i, j: abs(i-j) > 1)
            add(f"{x} 和 {y} 之间恰好隔着两个任务", lambda i, j: abs(i-j) == 3)
    rng.shuffle(rules)
    remaining = orders
    selected = []
    for rule in rules:
        survivors = [order for order in remaining if rule[1](order)]
        if len(survivors) < len(remaining):
            selected.append(rule)
            remaining = survivors
        if len(remaining) == 1:
            break
    # 删除多余约束并穷举全部 720 个排列，验证随机生成的目标确为唯一解。
    for candidate in selected.copy():
        subset = [rule for rule in selected if rule is not candidate]
        if sum(all(test(o) for _, test in subset) for o in orders) == 1:
            selected = subset
    assert [o for o in orders if all(test(o) for _, test in selected)] == [target]
    constraints = "；".join(text for text, _ in selected)
    prompt = (
        "六个任务 " + "、".join(letters) + " 各占一个时段，从早到晚共六个时段，每段恰有一个任务。\n"
        + constraints + "。\n只写从最早到最晚的六个任务字母，连写，不加空格。"
    )
    return prompt, "".join(target)


def totals(rng):
    sku = rng.sample(list("ABCDEFGHJKLMNPRST"), 5)
    prices = rng.sample(range(2, 10), 4)
    catalog = {s: (g, p) for s, g, p in zip(sku[:4], ["甲", "乙", "甲", "乙"], prices)}
    oid = rng.sample(range(11, 99), 6)
    def row(i, rev, code, status="有效"):
        return (oid[i], rev, sku[code], rng.randint(2, 8), status)

    rows = [
        row(0, 1, 1), row(0, 2, 0), row(1, 1, 1),
        row(2, 1, 2), row(2, 3, 2, "撤销"), row(3, 1, 0), row(3, 2, 4),
        row(4, 1, 3, "撤销"), row(4, 2, 3), row(5, 1, 2),
    ]
    rng.shuffle(rows)
    latest = {}
    for receipt in rows:
        key, revision = receipt[:2]
        if key not in latest or revision > latest[key][1]:
            latest[key] = receipt
    result = {"甲": 0, "乙": 0}
    for _, _, code, qty, status in latest.values():
        if code in catalog and status == "有效":
            group, unit = catalog[code]
            result[group] += unit * qty
    # 第二种实现以反连接筛去旧版，再连接目录、分组求和。
    with sqlite3.connect(":memory:") as db:
        db.execute("create table records(id, rev, sku, qty, status)")
        db.execute("create table catalog(sku, grp, price)")
        db.executemany("insert into records values(?,?,?,?,?)", rows)
        db.executemany("insert into catalog values(?,?,?)", [(s,*v) for s,v in catalog.items()])
        sql = """select c.grp, sum(c.price*r.qty) from records r join catalog c on c.sku=r.sku
                 where r.status='有效' and not exists
                     (select 1 from records s where s.id=r.id and s.rev>r.rev)
                 group by c.grp"""
        assert dict(db.execute(sql)) == result
    listings = list(catalog.items())
    rng.shuffle(listings)
    products = "，".join(f"{s}/{g}/{u}" for s,(g,u) in listings)
    data = "，".join("/".join(map(str, fields)) for fields in rows)
    prompt = (
        "核对两组订单金额。每个订单号只保留版本号最大的一行，再剔除已撤销或商品不在目录内的行。"
        "每行金额为单价乘数量。\n目录（商品/组/单价）：" + products +
        "。\n订单（订单号/版本号/商品/数量/状态）：" + data +
        "。\n只写甲组总额和乙组总额，用一个英文逗号隔开，不写单位。"
    )
    return prompt, f"{result['甲']},{result['乙']}"


def generate():
    rng = random.Random(SEED)
    rows = []
    for prefix, family, build in [
        ("D", "优先队列", dispatch), ("P", "唯一排程", schedule), ("J", "版本订单聚合", totals)
    ]:
        for i in range(1, 4):
            prompt, answer = build(rng)
            rows.append({"id": f"{prefix}{i}", "family": family, "prompt": prompt, "answer": answer})
    assert len({r["answer"] for r in rows}) == len(rows)
    assert all(r["answer"] not in r["prompt"] for r in rows)
    return rows


if __name__ == "__main__":
    path = Path(__file__).with_name("prompts.json")
    path.write_text(json.dumps(generate(), ensure_ascii=False, indent=2)+"\n", encoding="utf8")
