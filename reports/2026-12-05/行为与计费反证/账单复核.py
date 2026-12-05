"""运行后用本地账本与回执重建对账结果.json。所有金额按十进制定点输入计算。"""

import json
from collections import Counter, defaultdict
from decimal import Decimal as D
from pathlib import Path


ROOT = Path(__file__).resolve().parent
RECEIPTS = ("逐笔计量回执", "编码与行为回执", "盲测回执", "独立原包回执", "盲回执单双流", "盲测放宽上限")
M = D(1_000_000)
SATURDAY = (D(".15"), D(".003"), D(".60"))
C2_BASE = (D("1"), D(".02"), D("4"))
GPT = (D("2"), D(".10"), D("10"))


def read(name):
    raw = (ROOT / name).read_text(encoding="utf-8")
    if name.endswith(".jsonl"):
        return [json.loads(line, parse_float=D) for line in raw.splitlines() if line.strip()]
    return json.loads(raw, parse_float=D)


def value(uncached, cached, out, rates):
    return (uncached * rates[0] + cached * rates[1] + out * rates[2]) / M


def delta(start, end):
    return {k: end["total"][k] - v for k, v in start["total"].items()}


def usage(row):
    u = row.get("usage") or {}
    ip = u.get("prompt_tokens", u.get("input_tokens"))
    op = u.get("completion_tokens", u.get("output_tokens"))
    total = u.get("total_tokens")
    if None in (ip, op, total):
        return None
    if ip + op != total:
        raise ValueError(f"{row['group']}/{row['case']} 的完整 usage 加和不符")
    cache = u.get("prompt_tokens_details", u.get("input_tokens_details", {})).get("cached_tokens")
    if cache is None:
        cache = u.get("prompt_cache_hit_tokens")
    return ip, op, total, cache


def count(row):
    status = row.get("status")
    stream = bool(row.get("body", row.get("request", {})).get("stream") or
                  "text/event-stream" in (row.get("content_type") or ""))
    stats = Counter(sent=1, http_200=int(status == 200), http_403=int(status == 403),
                    timeout=int("timeout" in (row.get("error") or "").lower()),
                    successful_sse=int(stream and status == 200), success_missing_usage=0,
                    successful_sse_missing_usage=0)
    u = usage(row)
    if u:
        stats.update({"with_usage": 1, "prompt_tokens": u[0], "completion_tokens": u[1], "total_tokens": u[2]})
    else:
        stats["success_missing_usage"] = int(status == 200)
        stats["successful_sse_missing_usage"] = int(status == 200 and stream)
    return stats


def price_calculations(group, d):
    units = (d["input_tokens"], d["cache_read_tokens"], d["output_tokens"])
    if d["cache_creation_tokens"] != 0:
        raise ValueError("出现缓存写入量，需扩展费率模型")
    if sum(units) != d["total_tokens"]:
        raise ValueError("账本 token 分项不平")
    cost, actual = d["cost"], d["actual_cost"]
    if group == "C2":
        saturday = value(*units, SATURDAY)
        reconstructed = value(*units, C2_BASE)
        return {"ledger_cost_recomputed": reconstructed, "ledger_cost_difference": cost-reconstructed,
                "actual_at_0.10_ledger_base": reconstructed * D(".10"),
                "official_saturday_reference": saturday, "public_0.05x_conditional": saturday * D(".05"),
                "material_0.095x_conditional": saturday * D(".095"),
                "actual_div_official": actual/saturday if saturday else None,
                "actual_div_public_0.05x": actual/(saturday*D(".05")) if saturday else None,
                "actual_div_material_0.095x": actual/(saturday*D(".095")) if saturday else None,
                "actual_div_ledger_cost": actual/cost if cost else None}
    standard = value(*units, GPT)
    return {"standard": standard, "ledger_cost_difference": cost-standard,
            "quarter_standard": standard * D(".25"), "actual_difference": actual-standard*D(".25"),
            "actual_div_standard": actual/standard if standard else None}


def reconcile(start, end, traffic):
    groups = {}
    for g in sorted(start):
        d = delta(start[g], end[g])
        records = traffic.get(g, Counter())
        groups[g] = {"key_delta": d, "observed_sent": records["sent"],
                     "ledger_minus_all_sent": d["requests"] - records["sent"],
                     "ledger_minus_non_403_attempts": d["requests"] - records["sent"] + records["http_403"],
                     "ledger_minus_received_tokens": d["total_tokens"] - records["total_tokens"],
                     "pricing": price_calculations(g, d)}
    drops = {g: D(end[g]["wallet_drop"]) - D(start[g]["wallet_drop"]) for g in start}
    actual = sum(v["key_delta"]["actual_cost"] for v in groups.values())
    return {"time_by_key": {k: v.get("time", v.get("at")) for k, v in end.items()},
            "observed_vendor_key_requests": sum(v["observed_sent"] for v in groups.values()),
            "key_requests_sum": sum(v["key_delta"]["requests"] for v in groups.values()),
            "ledger_minus_all_sent": sum(v["ledger_minus_all_sent"] for v in groups.values()),
            "key_actual_cost_sum": actual,
            "wallet_drop_by_read": drops, "wallet_minus_key_actual_by_read": {g: v-actual for g,v in drops.items()},
            "groups": groups}


def isolated(receipts):
    trials = {(r["group"], r["case"]): r for r in receipts}
    result = []
    for row in read("逐笔计量台账.jsonl"):
        g, case = row["group"], row["case"]
        u = usage(trials[g, case])
        d = delta(row["before"], row["after"])
        aligned = (u is not None and d["requests"] == 1 and
                   (d["input_tokens"] + d["cache_read_tokens"], d["output_tokens"], d["total_tokens"]) == u[:3])
        result.append({"group": g, "case": case, "before": row["before"]["at"], "after": row["after"]["at"],
                       "single_and_matching": aligned, "receipt_input_output_total": u[:3],
                       "key_delta": d, "wallet_delta": D(row["after"]["wallet_drop"])-D(row["before"]["wallet_drop"]),
                       "other_key_requests_vs_one": d["requests"]-1, "pricing": price_calculations(g, d)})
    return result


def blind_price(receipts):
    by_cap = defaultdict(Counter)
    for row in receipts:
        if row["group"] != "C2":
            continue
        stats = by_cap[row["body"]["max_tokens"]]
        ip, op, _, cache = usage(row)
        stats.update({"n": 1, "prompt_including_cache": ip, "completion": op, "over_cap": int(op > row["body"]["max_tokens"])})
        if cache is None:
            stats["unknown_cache_requests"] += 1
            stats["input_with_unknown_cache_split"] += ip
        else:
            stats["disclosed_cached"] += cache
    result = {}
    for cap, s in sorted(by_cap.items()):
        low_hit = s["disclosed_cached"]
        high_hit = low_hit + s["input_with_unknown_cache_split"]
        amounts = {}
        for label, hit in [("all_uncertain_input_cached", high_hit), ("no_uncertain_input_cached", low_hit)]:
            ip, op = s["prompt_including_cache"] - hit, s["completion"]
            official = value(ip, hit, op, SATURDAY)
            amounts[label] = {"uncached": ip, "cached": hit, "output": op, "official": official,
                              "public_0.05x": official*D(".05"), "material_0.095x": official*D(".095"),
                              "ledger_coefficients_conditional": value(ip, hit, op, C2_BASE)*D(".1")}
        result[cap] = {"receipt_counts": dict(s), "price_range": amounts}
    return result


def group_map(rows):
    return {r["group"]: r for r in rows}


def observed_estimates(counters, blind, first_window, intervals):
    by_group = {}
    for g in ("C3", "C4"):
        if first_window["groups"][g]["key_delta"]["cache_read_tokens"] != 0:
            raise ValueError("当前窗口出现 GPT 缓存读取，需采用细分估价")
        r = counters[g]
        amount = value(r["prompt_tokens"], 0, r["completion_tokens"], GPT) * D(".25")
        by_group[g] = {"complete_usage_responses": r["with_usage"], "low": amount, "high": amount}
    prices = [c["price_range"] for c in blind.values()]
    by_group["C2"] = {"complete_usage_responses": counters["C2"]["with_usage"],
                      "low": sum(c["all_uncertain_input_cached"]["ledger_coefficients_conditional"] for c in prices),
                      "high": sum(c["no_uncertain_input_cached"]["ledger_coefficients_conditional"] for c in prices)}
    low = sum(s["low"] for s in by_group.values())
    high = sum(s["high"] for s in by_group.values())
    observed = [r for r in intervals if r["single_and_matching"]]
    return {"按已收用量而非钱包估算": by_group, "总额下界": low, "总额上界": high,
            "包含在估算中的单笔匹配": [{k: r[k] for k in ("group", "case", "receipt_input_output_total")}
                                 | {"actual_cost": r["key_delta"]["actual_cost"]} for r in observed],
            "单笔匹配金额之和": sum(r["key_delta"]["actual_cost"] for r in observed),
            "首次空闲混合账本减回执估算": [first_window["key_actual_cost_sum"]-high, first_window["key_actual_cost_sum"]-low],
            "解释": "用户确认有其他并发调用。差额混合已知并发、未取得完整回执的请求、入账时点及估价口径，不能逐笔拆分或全归其他调用；两笔单笔已包含于估计，不能再加。"}


def main():
    files = {name: read(name + ".jsonl") for name in RECEIPTS}
    counters, file_counts, missing = defaultdict(Counter), {}, []
    for name, observations in files.items():
        local = defaultdict(Counter)
        for line, row in enumerate(observations, 1):
            stats = count(row)
            counters[row["group"]].update(stats)
            local[row["group"]].update(stats)
            if stats["success_missing_usage"]:
                missing.append([name, line, row["group"], row["case"]])
        file_counts[name] = local
    total = Counter()
    for c in counters.values():
        total.update(c)
    start = group_map(read("初始用量.json"))
    idle = read("空闲窗口.json")
    windows = [group_map(r["groups"]) for r in idle]
    if not windows:
        raise ValueError("缺少空闲期读数")
    first_window = reconcile(start, windows[0], counters)
    intervals = isolated(files["逐笔计量回执"])
    blind = blind_price(files["盲测回执"]+files["盲测放宽上限"])
    data = {
        "方法": ["金额以美元计。所有金额按 Decimal 计算；JSON 内十进制金额以字符串保留。",
               "同钱包三个分组的 wallet_drop 是同一余额的三次读取，每次各自与起点作差，不叠加。",
               "R 是独立参考端，列出其实验请求量，不归入这三个待核对 key 的钱包。",
               "用户确认该时段这些分组密钥或共享钱包存在其他调用。ledger_minus_all_sent 使用全部已发尝试（含 403、超时）；另列剔除 403 口径。金额不作本轮独占支出，无法逐笔标识其他调用者或入账时间。",
               "C2 账本 input_tokens 与 cache_read_tokens 是两个分项；HTTP prompt_tokens 包含缓存输入。盲测回执缺缓存细分时给出全命中和全未命中两个界。",
               "C2 每百万 token 的周六公开非峰价按未命中/缓存命中/输出 0.15/0.003/0.60；首轮账本 cost 拟合 1/0.02/4，actual_cost 系数 0.10。C3/C4 按 2/0.10/10 和 0.25 倍复算。",
               "两个对外倍率的条件金额假定指向相同分组和相同的公开优惠基准；仅凭这些条件对比不能识别具体交易条款。"],
        "来源": {"DeepSeek周六价表": "https://api-docs.deepseek.com/quick_start/pricing/",
                 "GPT标准价": "https://developers.openai.com/api/docs/models/gpt-6.1-sol",
                 "宣传与本地摘录": "公开口径.json", "C2账本公式基线": "../技术报告.md"},
        "按文件和组": file_counts, "按组": counters, "合计": total, "成功但无完整用量": missing,
        "初始至首次空闲": first_window,
        "初始至末次空闲": reconcile(start, windows[-1], counters),
        "空闲期全部读数": [{"read": r["read"], **reconcile(windows[0], w, {})} for r,w in zip(idle, windows)],
        "计量隔离区间": intervals, "C2两个上限组按实际回执量估算": blind,
        "本采集器回执估价与已匹配实扣": observed_estimates(counters, blind, first_window, intervals),
    }
    quiet_path = ROOT / "静默区间.json"
    if quiet_path.exists():
        quiet = read(quiet_path.name)
        if "end" in quiet:
            data["独立静默区间"] = reconcile(group_map(quiet["start"]), group_map(quiet["end"]), {})
    (ROOT / "对账结果.json").write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str)+"\n", encoding="utf-8")
    for g, stats in sorted(counters.items()):
        print(g, f"发送 {stats['sent']}，200 {stats['http_200']}，超时 {stats['timeout']}，403 {stats['http_403']}，"
              f"完整用量 {stats['with_usage']}，输入/输出/总量 {stats['prompt_tokens']}/{stats['completion_tokens']}/{stats['total_tokens']}，"
              f"成功 SSE 无用量 {stats['successful_sse_missing_usage']}/{stats['successful_sse']}")
    for label in ("初始至首次空闲", "初始至末次空闲"):
        info = data[label]
        print(label, f"台账 {info['key_requests_sum']} 笔，比采集记录多 {info['ledger_minus_all_sent']} 笔，"
              f"实扣 {info['key_actual_cost_sum']}，钱包净减读数 {info['wallet_drop_by_read']}")
    print(f"空闲采样 {len(windows)} 组，隔离区间单笔匹配 {sum(r['single_and_matching'] for r in data['计量隔离区间'])}/8")


if __name__ == "__main__":
    main()
