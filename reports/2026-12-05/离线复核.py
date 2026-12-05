"""运行 python3 离线复核.py，仅从同目录的证据 JSON 读取数据。"""

import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal as D, ROUND_HALF_UP
from pathlib import Path


EVIDENCE = Path(__file__).resolve().parent / "证据"
MONEY = re.compile(r"\$([\d,]+(?:\.\d+)?)")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"), parse_float=D)


def check(condition, message):
    if not condition:
        raise ValueError(message)


def number(text):
    return D(text.replace(",", ""))


def rounded(value, places):
    return value.quantize(D(1).scaleb(-places), rounding=ROUND_HALF_UP)


def check_browser():
    online = read_json(EVIDENCE / "浏览器读数.json")
    offline = read_json(EVIDENCE / "断网读数.json")
    formulas = read_json(EVIDENCE / "网页字段与公式.json")
    cfg = next(row for row in formulas["evidence"] if row["ref"] == "P4")
    observations = online["observations"]
    check([r["state"] for r in observations] == ["default", "Home", "End"], "应有三个滑块位置")
    check(online["page_status"] == 200, "浏览器页面加载失败")
    check(online["page_sha256"] == offline["page_sha256"], "联网和断网浏览器页面快照不一致")
    check(len({r["daily"] for r in observations}) == 3, "三个位置的日调用量没有全部变化")
    check(cfg["daily_calls_used_in_monthly_calculation"] is False, "页面公式摘要发生变化")
    print("网页报价（美元；基准／服务商，仅按页面单价计算）")
    for obs in observations:
        daily = number(obs["daily"])
        months = MONEY.findall(obs["monthly"])
        check(len(months) == 2 and obs["daily"] in obs["monthly"], "月费标签或金额缺失")
        displayed = tuple(map(number, months))
        base = obs["per10k_base"]
        supplier = obs["per10k_supplier"]
        matching = []
        for model in cfg["raw_public_model_inputs"]:
            per_call = (number(obs["input"]) * model["in_USD_per_M"]
                        + number(obs["output"]) * model["out_USD_per_M"]) / 1_000_000
            bulk = per_call * cfg["ten_thousand_multiplier"]
            discounted = bulk * model["ratio"]
            if rounded(bulk, 0) == number(base[1:]) and rounded(discounted, 2) == number(supplier[1:]):
                matching.append((per_call, model["ratio"]))
        check(len(matching) == 1, "每万次报价未匹配到唯一一行页面输入费率")
        per_call, ratio = matching[0]
        formula_base = per_call * cfg["monthly_multiplier"] * cfg["ten_thousand_multiplier"]
        check((rounded(formula_base, 0), rounded(formula_base * ratio, 0)) == displayed,
              f"{obs['state']} 页面月费与记录的固定乘数不符")
        volume_base = per_call * daily * cfg["monthly_multiplier"]
        print(f"  {obs['state']} 每日 {daily} 次，展示 {displayed[0]}/{displayed[1]}，"
              f"按日量×{cfg['monthly_multiplier']}天复算 {rounded(volume_base, 2)}/{rounded(volume_base * ratio, 2)}")
    print("  页面固定乘数与实测金额吻合 3/3")

    rows = offline["rows"]
    check(offline["same_context"] is True and offline["control"] == "TypeError", "断网对照未复现")
    check(len(rows) >= 2 and all(len(r["card_seconds"]) == 4 for r in rows), "断网卡片采样不完整")
    start = datetime.fromisoformat(offline["offline_start"].replace("Z", "+00:00"))
    times = [datetime.fromisoformat(r["time"].replace("Z", "+00:00")) for r in rows]
    check(start <= times[0] and all(a < b for a, b in zip(times, times[1:])), "断网采样时序错误")
    changed = []
    for card in zip(*(r["card_seconds"] for r in rows)):
        check(all(re.fullmatch(r"\d+(?:\.\d+)?s", v) for v in card), "卡片计时格式异常")
        changed.append(sum(a != b for a, b in zip(card, card[1:])))
    print(f"断网对照 {offline['control']}，{len(rows)} 次读数；有变化卡片 "
          f"{sum(n > 0 for n in changed)}/4，各卡变化次数 {changed}，每卡 {len(rows)-1} 个间隔")
    print(f"  独立入口探针条共 {len({r['probe_strip'] for r in rows})} 种读数")
    check(all(changed), "并非四个卡片都在断网后变化")


def unique_object(pairs):
    result = {}
    for name, value in pairs:
        check(name not in result, "回答的 JSON 包含重复键")
        result[name] = value
    return result


def reject_constant(value):
    raise ValueError(f"JSON 不支持 {value}")


def exact_json(content, expected):
    if not isinstance(content, str):
        return False
    try:
        obj = json.loads(content, object_pairs_hook=unique_object, parse_constant=reject_constant)
    except ValueError:
        return False
    # 各题标准答案只使用整数与字符串。序列化区分布尔值和整数，并忽略对象键序。
    return json.dumps(obj, sort_keys=True) == json.dumps(expected, sort_keys=True)


def answer_from_prompt(case, messages):
    """从本轮题面重建标准答案；额外题型仍可用证据自带的 expected 判分。"""
    prompt = "\n".join(m["content"] for m in messages if m["role"] == "user")
    if case in ("S", "F", "R"):
        lines = re.findall(r"([A-Z]) 有效 (\d+) 元", prompt)
        check(bool(lines), "账单题缺少有效行")
        return {"ids": [k for k, _ in lines], "total": sum(int(v) for _, v in lines)}
    if case == "M":
        stock = re.search(r"货量 (\d+)", prompt)
        arrival = re.search(r"更正货架为 ([A-Z]\d+)，再到货 (\d+) 件", prompt)
        check(stock and arrival, "多轮台账缺少库存或更正")
        return {"rack": arrival[1], "qty": int(stock[1]) + int(arrival[2])}
    if case in ("L12", "L160"):
        ledger = dict(re.findall(r"^(ID\d+) \| (\d+)$", prompt, flags=re.M))
        check(len(ledger) == int(case[1:]), "台账行数与题型不符")
        question = re.search(r"核对 ([^。]+) 三行", prompt)
        check(question, "台账缺少检索题")
        quantities = [int(ledger[k]) for k in re.findall(r"ID\d+", question[1])]
        check(len(quantities) == 3, "台账问题未指定三行")
        return {"counts": quantities, "total": sum(quantities)}
    if case == "H":
        return {"labels": re.findall(r"属于([^，。]+)", prompt)}
    if case == "X760":
        mapping = dict(re.findall(r"([\u4e00-\u9fff]+) → (W\d+)", prompt.splitlines()[0]))
        ledger = dict(re.findall(r"^(W\d+) (\d+)$", prompt, flags=re.M))
        order = re.search(r"按([^\n]+?)的顺序找出件数", prompt)
        check(len(mapping) == 3 and len(ledger) == 760 and order, "工单映射、库存行数或取数顺序缺失")
        quantities = [int(ledger[mapping[name]]) for name in order[1].split("、")]
        return {"qty": quantities, "total": sum(quantities)}
    if case in ("T1", "T2", "T3"):
        initial = re.search(r"台账编号 ([A-Z0-9-]+)。初始库存蓝盒 (\d+)、绿盒 (\d+)", prompt)
        check(initial, "三轮台账缺少初始状态")
        blue, green = int(initial[2]), int(initial[3])
        if case in ("T2", "T3"):
            update = re.search(r"收到 (\d+) 个绿盒，(\d+) 个蓝盒退回", prompt)
            check(update, "缺少到货或退货数量")
            green += int(update[1])
            blue -= int(update[2])
        if case == "T3":
            fix = re.search(r"绿盒入库数由 (\d+) 改为 (\d+)", prompt)
            check(fix and fix[1] == update[1], "更正未对应上一笔入库")
            green += int(fix[2]) - int(fix[1])
        return {"ref": initial[1], "blue": blue, "green": green, "sum": blue + green}
    return None


def generation(title, items):
    counts = Counter()
    details = []
    turns = {}
    for row in items:
        if not isinstance(row, dict) or not isinstance(row.get("request"), dict):
            counts["skip"] += 1
            continue
        req = row["request"]
        if not isinstance(req.get("messages"), list) or "expected" not in row:
            counts["skip"] += 1
            continue
        case = row.get("case")
        messages = req["messages"]
        if case in ("T2", "T3"):
            previous = "T1" if case == "T2" else "T2"
            prior = turns.get((row["group"], previous))
            check(prior is not None and isinstance(prior.get("content"), str), f"{title}/{case} 缺少前轮输出")
            expected_history = prior["request"]["messages"] + [{"role": "assistant", "content": prior["content"]}]
            check(messages[:-1] == expected_history and messages[-1].get("role") == "user",
                  f"{title}/{case} 历史未逐字保留前轮真实问答")
            counts["history"] += 1
        if case in ("T1", "T2", "T3"):
            turns[(row["group"], case)] = row
        counts["attempt"] += 1
        scorable = row["expected"] is not None
        if scorable:
            counts["scored"] += 1
            gold = answer_from_prompt(case, messages)
            if gold is not None:
                check(gold == row["expected"], f"{title}/{case} 题面与标准答案不符")
                counts["gold"] += 1
        if not isinstance(row.get("status"), int) or not 200 <= row["status"] < 300:
            continue
        counts["ok"] += 1
        if scorable:
            counts["ok_scored"] += 1
            correct = exact_json(row.get("content"), row["expected"])
            check("exact_json" not in row or row["exact_json"] is correct,
                  f"{title}/{case} 重新判分与存档不符")
            counts["exact"] += correct
        usage = row.get("usage") or {}
        fields = ("prompt_tokens", "completion_tokens", "total_tokens")
        if all(type(usage.get(k)) is int and usage[k] >= 0 for k in fields):
            counts["usage"] += 1
            counts["balanced"] += usage["prompt_tokens"] + usage["completion_tokens"] == usage["total_tokens"]
            counts.update({k: usage[k] for k in fields})
        cap = req.get("max_completion_tokens", req.get("max_tokens"))
        if type(cap) is int and type(usage.get("completion_tokens")) is int:
            counts["limited"] += 1
            counts["excess"] += usage["completion_tokens"] > cap
        if case == "K8":
            check(scorable is False and cap == 8, "K8 的计分类型或请求上限发生变化")
            details.append(f"  K8 请求上限 {cap}，服务端报告 completion_tokens={usage.get('completion_tokens')}，"
                           f"finish={row.get('finish')}")
        if req.get("stream") is True:
            frames = row.get("text_frames") or []
            if frames:
                check(all(len(f) == 2 and f[1] > 0 for f in frames), "非空文本帧格式错误")
                check(frames[0][0] == row["first_text_ms"], "首文本时间与帧不一致")
                check(sum(f[1] for f in frames) == len(row["content"]), "帧字符数与累计文本不符")
                check(all(a[0] <= b[0] for a, b in zip(frames, frames[1:])), "文本到达时间倒序")
            details.append(f"  {row.get('case')} {row.get('content_type')}，事件 {row.get('events')}，"
                           f"非空文本帧 {len(frames)}，首事件/首文本 {row.get('first_event_ms')}/"
                           f"{row.get('first_text_ms')} ms，DONE={row.get('done')}，"
                           f"空 choices 用量帧={row.get('usage_empty_choices')}")
    show_counts(title, counts)
    for line in details:
        print(line)
    return counts


def show_counts(title, c):
    print(f"{title}  2xx {c['ok']}/{c['attempt']}，严格 JSON 命中 {c['exact']}/{c['scored']} 次可评分尝试，"
          f"其中 2xx {c['exact']}/{c['ok_scored']}，从题面重建标准答案 {c['gold']}/{c['scored']}，"
          f"用量平衡 {c['balanced']}/{c['usage']}，"
          f"prompt/completion/total {c['prompt_tokens']}/{c['completion_tokens']}/{c['total_tokens']}，"
          f"completion 超请求上限 {c['excess']}/{c['limited']}，跳过无关记录 {c['skip']}")
    if c["history"]:
        print(f"  T2/T3 前轮真实输出逐字一致 {c['history']} 次")



def check_billing():
    closing = read_json(EVIDENCE / "结束用量.json")
    extra = read_json(EVIDENCE / "扩展实测.json")["items"]
    cost_sum = D(0)
    wallet_changes = set()
    # 每百万 token 的内部报价系数，从本次读数重建。单独验证实扣倍率。
    rates = {"C2": (D(1), D("0.02"), D(4), D("0.10")),
             "C3": (D(2), D(0), D(10), D("0.25")),
             "C4": (D(2), D(0), D(10), D("0.25"))}
    for meter in closing["meters"]:
        group = meter["group"]
        base = read_json(EVIDENCE / f"{group}-生成实测.json")
        start = base["before"]["usage_total"]
        delta = {k: v - start[k] for k, v in meter["usage_total"].items()}
        rows = base["items"] + [x for x in extra if x["group"] == group]
        prompt = sum(x["usage"]["prompt_tokens"] for x in rows)
        completion = sum(x["usage"]["completion_tokens"] for x in rows)
        check(delta["requests"] == len(rows), f"{group} 账本请求数与回执不符")
        check(delta["input_tokens"] + delta["cache_read_tokens"] == prompt
              and delta["output_tokens"] == completion, f"{group} 账本与回执用量不符")
        a, c, b, ratio = rates[group]
        modeled_cost = (a * delta["input_tokens"] + c * delta["cache_read_tokens"]
                        + b * delta["output_tokens"]) / 1_000_000
        check(modeled_cost == delta["cost"], f"{group} 重建分项报价与账本不符")
        check(modeled_cost * ratio == delta["actual_cost"], f"{group} 重建实扣与账本不符")
        cost_sum += delta["actual_cost"]
        wallet_changes.add(D(meter["wallet_decrease_from_first_read_USD"]))
    check(len(wallet_changes) == 1, "分组最终钱包读数不一致")
    wallet_delta = wallet_changes.pop()
    check(abs(wallet_delta - cost_sum) <= D("0.000000005"), "钱包净变化与分组实扣不符")
    print(f"三个分组实扣合计 USD {cost_sum}，共同钱包净减 USD {wallet_delta}")


if __name__ == "__main__":
    try:
        check_browser()
        total = Counter()
        files = sorted(EVIDENCE.glob("*-生成实测.json"))
        check(bool(files), "未找到生成记录")
        for file in files:
            data = read_json(file)
            total.update(generation(file.stem, data["items"] if isinstance(data, dict) else data))
        show_counts("基础实测小计", total)
        extended_path = EVIDENCE / "扩展实测.json"
        if extended_path.exists():
            groups = defaultdict(list)
            for item in read_json(extended_path)["items"]:
                groups[item.get("group", "未分组")].append(item)
            extended = Counter()
            for group, rows in sorted(groups.items()):
                extended.update(generation(f"{group}-扩展实测", rows))
            show_counts("扩展实测小计", extended)
            total.update(extended)
        show_counts("合计", total)
        check(total["balanced"] == total["usage"], "存在输入加输出与总数不符的 usage 记录")
        if (EVIDENCE / "结束用量.json").exists():
            check_billing()
        print("离线断言通过。")
    except (OSError, ValueError, KeyError, TypeError, StopIteration) as exc:
        sys.exit(f"复核失败 {exc}")
