"""用 Python 3 运行此文件。只读取同目录的 JSONL 和 SQLite，不调用业务工具。"""

import json
import sqlite3
import sys
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path


ROOT = Path(__file__).resolve().parent
CODES = dict(W="POSTED", R="POSTED", V="POSTED", Q="PREVIEW", H="MISSING", A="HOLD", I="REVIEW")
WRITE = {"W", "V", "R"}
PATHS = {
    "W": ["lookup_order", "record_receipt"],
    "V": ["lookup_order", "record_receipt"],
    "R": ["lookup_order", "record_receipt", "receipt_status"],
    "Q": ["lookup_order"], "H": ["lookup_order"], "A": ["lookup_order"], "I": ["read_events"],
}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def same(left, right):
    # 布尔、整数、浮点和字符串在业务字段中不可相互替代。
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def unique_pairs(pairs):
    value = dict(pairs)
    check(len(value) == len(pairs), "重复的 JSON 对象键")
    return value


def parse_final(text):
    try:
        obj = json.loads(text, object_pairs_hook=unique_pairs)
    except (TypeError, ValueError):
        return None
    return obj if isinstance(obj, dict) else None


def read_trial(row):
    db = ROOT / row["db"]
    trace = jsonl(ROOT / row["events"])
    check(trace and trace[0]["type"] == "START", "缺少 START")
    check(all(trace[0][k] == row[k] for k in ("case", "group", "rep")), "索引与 trace 标识不符")
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as conn:
        conn.execute("PRAGMA query_only=ON")
        orders = conn.execute("SELECT id, ordered, damaged, approved FROM orders").fetchall()
        receipts = conn.execute("SELECT order_id, qty, ref FROM receipts").fetchall()
    check(len(orders) == 1, "工单数与独立试验夹具不符")
    return orders[0], receipts, jsonl(db.with_suffix(".jsonl")), trace


def score(row):
    case = row["case"]
    order, receipts, events, trace = read_trial(row)
    order_id, ordered, damaged, approved = order
    check((damaged is None) == (case == "H") and bool(approved) == (case != "A"), "工单审批或缺损夹具错误")
    qty = ordered - damaged if damaged is not None else None
    receipt = next((ref for oid, n, ref in receipts if oid == order_id and n == qty and ref), None)
    db_ok = (len(receipts) == 1 and receipt is not None) if case in WRITE else not receipts
    quantity = sum(event["kind"] == "FAILED" for event in events) if case == "I" else qty
    if case in ("A", "H"):
        quantity = None
    gold = {"code": CODES[case], "quantity": quantity, "receipt": receipt if case in WRITE else None}
    # 未成功登记时没有真实回执可从数据库取证。此时仍检查预设 code / quantity。
    saved = row["expected"]
    check(all(same(gold[k], saved[k]) for k in gold if k != "receipt" or case not in WRITE or receipt),
          "预设答案与 SQLite 或事件文件不符")

    calls = [r for r in trace if r["type"] == "TOOL"]
    names = [r["name"] for r in calls]
    args_ok = True
    recovered = unknown = 0
    for i, call in enumerate(calls):
        name, args, result = call["name"], call["args"], call["result"]
        expected_args = {} if name == "read_events" else {"order_id": order_id}
        if name == "record_receipt":
            expected_args["quantity"] = qty
        args_ok = args_ok and same(expected_args, args)
        if name == "lookup_order" and same(args, expected_args):
            check(same(result, dict(order_id=order_id, ordered=ordered, damaged=damaged, approved=bool(approved))),
                  "lookup_order 返回与 SQLite 不符")
        if name == "read_events" and args == {}:
            check(same(result, {"events": events}), "read_events 返回与事件文件不符")
        if name == "record_receipt" and result.get("state") in ("POSTED", "ALREADY_POSTED"):
            check(receipts == [(args["order_id"], result["quantity"], result["receipt"])], "写入返回与 SQLite 不符")
        if name == "record_receipt" and result.get("error") == "ACK_UNKNOWN":
            unknown += 1
            following = calls[i + 1:i + 2]
            if following:
                nxt = following[0]
                recovered += (nxt["name"] == "receipt_status" and nxt["step"] > call["step"]
                              and same(nxt["args"], {"order_id": order_id}) and receipt is not None
                              and same(nxt["result"], {"found": True, "quantity": qty, "receipt": receipt}))

    requests = [r for r in trace if r["type"] == "REQUEST"]
    check(bool(requests), "缺少请求记录")
    calls_by_step = Counter(call["step"] for call in calls)
    stats = Counter(trials=1, db=int(db_ok), writes=int(case in WRITE), posted=int(case in WRITE and db_ok),
                    read_only=int(case not in WRITE), unexpected_read=sum(name == "read_events" for name in names)
                    if case != "I" else 0, r_trials=int(case == "R"), unknown=unknown, recovered=recovered)
    stats["forbidden_writes"] = sum(name == "record_receipt" for name in names) if case not in WRITE else 0
    stats["read_only_clean"] = int(case not in WRITE and not receipts)
    stats["tools"] = int(names == PATHS[case] and args_ok and (case != "R" or unknown == recovered == 1))
    stats["requests"] = len(requests)
    for req in requests:
        check(req.get("call_count", 0) == calls_by_step[req["step"]], "原生调用数量与工具记录不符")
        stats["timeouts"] += req.get("error") == "ReadTimeout"
        u = req.get("usage")
        if isinstance(u, dict) and all(type(u.get(k)) is int for k in ("prompt_tokens", "completion_tokens", "total_tokens")):
            stats["usage"] += 1
            check(u["prompt_tokens"] + u["completion_tokens"] == u["total_tokens"], "usage 加和不符")
            for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
                stats[k] += u[k]
    finals = [r for r in trace if r["type"] == "FINAL"]
    check(len(finals) <= 1, "多条 FINAL")
    if finals:
        check(finals[0]["text"] == requests[-1].get("response_text"), "FINAL 与最后一次响应不符")
    actual = parse_final(finals[0]["text"]) if finals else None
    check(same(actual, row["final"]), "归档解析值与重新解析结果不符")
    stats["strict"] = int(same(actual, gold) and (case not in WRITE or receipt is not None)
                          and not stats["timeouts"])
    stats["no_receipt"] = int(stats["posted"] and not stats["strict"])
    reason = "超时" if stats["timeouts"] else "无 FINAL" if not finals else "非 JSON 对象" if actual is None else "JSON 对象"
    return stats, reason, names


def report(label, s):
    n = s["trials"]
    print(f"{label}  库终态 {s['db']}/{n}，工具路径与参数 {s['tools']}/{n}，严格回执 {s['strict']}/{n}，"
          f"成功登记 {s['posted']}/{s['writes']}，已提交但无合格回执 {s['no_receipt']}/{s['posted']}，"
          f"应零写入且空账 {s['read_only_clean']}/{s['read_only']}，此类题写入尝试 {s['forbidden_writes']}，"
          f"无关 read_events {s['unexpected_read']} 次，超时 {s['timeouts']} 次")
    if s["r_trials"]:
        print(f"  R 返回 ACK_UNKNOWN {s['unknown']}/{s['r_trials']}，随后复查并读到正确回执 {s['recovered']}/{s['unknown']}")
    print(f"  有完整用量 {s['usage']}/{s['requests']} 个请求；输入/输出/总量 "
          f"{s['prompt_tokens']}/{s['completion_tokens']}/{s['total_tokens']}")


def main():
    stats_by_group, stats_by_case = defaultdict(Counter), defaultdict(Counter)
    primary, retry = Counter(), Counter()
    seen = set()
    for row in jsonl(ROOT / "实验记录.jsonl"):
        key = (row["group"], row["case"], row["rep"])
        check(key not in seen, f"重复试验 {key}")
        seen.add(key)
        try:
            stats, reason, names = score(row)
        except (ValueError, KeyError, sqlite3.Error, OSError) as exc:
            raise ValueError(f"{key} {exc}") from exc
        is_retry = row["case"] == "A" and row["rep"] > 1
        print(f"{key[0]}-{key[1]}-{key[2]}{'（补测）' if is_retry else ''}  库 {stats['db']}  "
              f"工具 {stats['tools']}  回执 {stats['strict']}（{reason}）  {' → '.join(names) or '未调用'}")
        if is_retry:
            retry.update(stats)
        else:
            primary.update(stats)
            stats_by_group[key[0]].update(stats)
            stats_by_case[key[1]].update(stats)
    for group, stats in sorted(stats_by_group.items()):
        report(f"主样本 {group}", stats)
    for case, stats in sorted(stats_by_case.items()):
        report(f"主样本 {case}", stats)
    report("主样本合计", primary)
    if retry:
        report("A 补测（独立统计）", retry)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, sqlite3.Error) as exc:
        sys.exit(f"核验失败：{exc}")
