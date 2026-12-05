"""离线重判盲题；解题只读题面，不导入出题程序或使用其随机种子。"""

from collections import Counter
import hashlib
import itertools
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parent
INPUT = {"main": "盲测回执.jsonl", "expanded": "盲测放宽上限.jsonl"}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_queue(prompt):
    actions = prompt.splitlines()[1].rstrip("。").split("，")
    arrivals, priorities, answer = [], {}, []
    for action in actions:
        if action == "取":
            peak = max(priorities.values())
            name = next(n for n in arrivals if priorities.get(n) == peak)
            del priorities[name]
            answer.append(name)
        elif action.startswith("撤"):
            del priorities[action[1:]]
        else:
            verb, name, level = re.fullmatch(r"(入|改)([A-Z])(\d+)", action).groups()
            if verb == "入":
                assert name not in arrivals
                arrivals.append(name)
            else:
                assert name in priorities
            priorities[name] = int(level)
    return "".join(answer)


def timetable(prompt):
    labels = re.findall("[A-Z]", prompt.splitlines()[0])
    rules = prompt.splitlines()[1].rstrip("。").split("；")
    return labels, rules


def violated(candidate, labels, rules):
    if sorted(candidate) != sorted(labels):
        return ["任务集合与题目不同"]
    errors = []
    for line in rules:
        a, b = re.findall("[A-Z]", line)
        i, j = candidate.index(a), candidate.index(b)
        if "早于" in line:
            valid, detail = i < j, f"{a} 在第 {i+1} 段，{b} 在第 {j+1} 段"
        elif "紧跟在" in line:
            valid, detail = i == j+1, f"{a} 在第 {i+1} 段，{b} 在第 {j+1} 段"
        elif "晚两个时段" in line:
            valid, detail = i == j+2, f"{a} 相对 {b} 的位置差为 {i-j}"
        elif "不相邻" in line:
            valid, detail = abs(i-j) != 1, f"实际相距 {abs(i-j)} 个时段"
        elif "隔着两个任务" in line:
            valid, detail = abs(i-j) == 3, f"实际间隔 {abs(i-j)-1} 个任务"
        else:
            raise ValueError(line)
        if not valid:
            errors.append(f"{line}（{detail}）")
    return errors


def read_join(prompt):
    lines = prompt.splitlines()
    catalog = {}
    for row in lines[1].split("：", 1)[1].rstrip("。").split("，"):
        sku, group, price = row.split("/")
        catalog[sku] = (group, int(price))
    rows = [s.split("/") for s in lines[2].split("：", 1)[1].rstrip("。").split("，")]
    totals = Counter()
    for oid in {r[0] for r in rows}:
        _, _, sku, qty, status = max((r for r in rows if r[0] == oid), key=lambda r: int(r[1]))
        if status == "有效" and sku in catalog:
            group, price = catalog[sku]
            totals[group] += int(qty)*price
    return f"{totals['甲']},{totals['乙']}"


def solve(item):
    case, prompt = item["id"], item["prompt"]
    if case.startswith("D"):
        return read_queue(prompt)
    if case.startswith("J"):
        return read_join(prompt)
    labels, rules = timetable(prompt)
    assert len(set(labels)) == 6
    solutions = ["".join(p) for p in itertools.permutations(labels) if not violated(p, labels, rules)]
    assert len(solutions) == 1
    return solutions[0]


def grade(row, prompt, answer):
    sent, case = row["body"], row["case"]
    assert row["prompt_sha256"] == sha(prompt.encode())
    assert sent["messages"][-1] == {"role": "user", "content": prompt}
    cap_key = next(k for k in ("max_tokens", "max_completion_tokens") if k in sent)
    token_count = (row.get("usage") or {}).get("completion_tokens")
    text = row.get("visible")
    result = {"group": row["group"], "id": case, "reference_answer": answer, "status": row.get("status"),
              "visible": text, "finish": row.get("finish"), "client_error": row.get("error"),
              "cap_name": cap_key, "cap": sent[cap_key], "reasoning_effort": sent.get("reasoning_effort"),
              "reported_completion_tokens": token_count, "above_cap": None if token_count is None else token_count > sent[cap_key],
              "format_correct": None, "content_correct_after_recovering_format": None, "strict_correct": False}
    if row.get("error") or row.get("status") != 200:
        result["outcome"] = "client_timeout" if row.get("error") == "ReadTimeout" else "no_successful_response"
        return result
    if text in ("", None):
        result["outcome"] = "length_empty" if row.get("finish") == "length" else "empty"
        return result
    if case.startswith("J"):
        result["format_correct"] = bool(re.fullmatch(r"\d+,\d+", text, re.ASCII))
        parsed = [int(x) for x in re.findall(r"-?\d+", text)]
        result["recovered_numbers"] = parsed
        result["content_correct_after_recovering_format"] = parsed == list(map(int, answer.split(",")))
    else:
        result["format_correct"] = bool(re.fullmatch("[A-Z]{"+str(len(answer))+"}", text))
        recovered = "".join(text.split())
        result["content_correct_after_recovering_format"] = recovered == answer
        if case.startswith("P"):
            result["violated_constraints"] = violated(recovered, *timetable(prompt))
    result["strict_correct"] = text == answer
    if result["strict_correct"]:
        result["outcome"] = "strict_correct"
    elif result["format_correct"]:
        result["outcome"] = "answer_wrong"
    elif result["content_correct_after_recovering_format"]:
        result["outcome"] = "format_wrong_only"
    else:
        result["outcome"] = "answer_and_format_wrong"
    return result


def summarize(rows, expected_ids):
    completions = [r["reported_completion_tokens"] for r in rows if r["reported_completion_tokens"] is not None]
    return {"attempted": len(rows), "http_200": sum(r["status"] == 200 for r in rows),
            "nonempty": sum(r["visible"] not in (None, "") for r in rows),
            "outcomes": dict(sorted(Counter(r["outcome"] for r in rows).items())),
            "strict_correct": sum(r["strict_correct"] for r in rows),
            "usage_present": len(completions), "above_cap": sum(r["above_cap"] is True for r in rows),
            "reported_completion_tokens_range": [min(completions), max(completions)] if completions else None,
            "unsent_case_ids": sorted(expected_ids-{r["id"] for r in rows})}


def main():
    questions = json.loads((ROOT/"prompts.json").read_bytes())
    prompts = {x["id"]: x["prompt"] for x in questions}
    answers = {x["id"]: solve(x) for x in questions}
    assert all(answers[x["id"]] == x["answer"] for x in questions)
    result = {"source_sha256": {name: sha((ROOT/name).read_bytes()) for name in ["prompts.json", *INPUT.values()]},
              "method": "从自然语言题面单独解析事件、排程约束及两个表，独立计算后才核对出题文件中的答案。严格正确要求可见正文逐字匹配，不去空格。另记录去格式后的实质判断。无成功响应及长度耗尽的空正文均单列，不能据此推断答错或拒答。",
              "reference_answers": answers, "summary": {}, "receipts": {}}
    for phase, name in INPUT.items():
        raw = [json.loads(s) for s in (ROOT/name).read_text().splitlines() if s.strip()]
        assert len({(x["group"], x["case"]) for x in raw}) == len(raw)
        graded = [grade(r, prompts[r["case"]], answers[r["case"]]) for r in raw]
        result["receipts"][phase] = sorted(graded, key=lambda r: (r["group"], r["id"]))
        result["summary"][phase] = {g: summarize([r for r in graded if r["group"] == g], set(answers))
                                     for g in sorted({r["group"] for r in graded})}
        if phase == "main":
            base = {(r["group"],r["id"]):r for r in graded}
            paired = []
            for case in answers:
                l, r = base["C3",case], base["C4",case]
                if not (l["status"] == r["status"] == 200):
                    continue
                paired.append({"id":case, "visible_equal":l["visible"] == r["visible"],
                               "C3_correct":l["strict_correct"], "C4_correct":r["strict_correct"]})
            result["C3_C4_main_pairs_with_both_responses"] = paired
    result["interpretation_limits"] = [
        "R 是另一商业入口，仅作为黑箱参考。未独立认证其权重与模型版本。",
        "扩展组同时把 320 提至 1536 并设置 reasoning_effort=none；未做单因素实验。C2 扩展仅完成 4 题。",
        "每线路每题每种配置只观测一次。共同有回执的配对会排除超时，另以全部尝试给出可用性分母。",
        "above_cap 比较服务自报 completion_tokens 与请求字段值，不代表独立测出的生成长度或实际扣款。",
    ]
    (ROOT/"盲题复核.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf8")


if __name__ == "__main__":
    main()
