"""直接运行时向标准输出写入 JSON，仅使用上一轮已归档的证据。"""

import hashlib
import json
from collections import Counter
from pathlib import Path


BASE = Path(__file__).resolve().parents[1]
PREVIOUS = BASE / "工具续评"


def rows(path):
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            yield number, json.loads(line)


def canonical_digest(obj):
    data = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def usage_fields(row):
    usage = row.get("usage", {})
    details = usage.get("completion_tokens_details", {})
    completion = usage.get("completion_tokens")
    reasoning = details.get("reasoning_tokens")
    return {"prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": completion,
            "reasoning_tokens": reasoning,
            "completion_minus_reasoning": None if reasoning is None else completion - reasoning}


def tool_finals():
    finals = []
    for line, item in rows(PREVIOUS / "实验记录.jsonl"):
        trace = list(rows(PREVIOUS / item["events"]))
        requests = [(n, r) for n, r in trace if r["type"] == "REQUEST"]
        last_line, last = requests[-1]
        captured = [r["text"] for _, r in trace if r["type"] == "FINAL"]
        text = last.get("response_text")
        if captured != ([text] if text is not None else []):
            raise ValueError(f"{item['events']} REQUEST、FINAL 不一致")
        finals.append({"group": item["group"], "case": item["case"], "rep": item["rep"],
                       "index_line": line, "trace": item["events"], "response_line": last_line,
                       "initial_request_sha256": requests[0][1]["request_sha256"],
                       "last_request_sha256": last["request_sha256"],
                       "response_sha256": last.get("response_sha256"),
                       "text": text, "http": last.get("status"), "error": last.get("error"),
                       "finish": last.get("finish"), "reasoning_chars": last.get("reasoning_chars"),
                       **usage_fields(last)})
    return finals


def controls():
    found = []
    for filename in ["回执格式对照.jsonl", "表达方式对照.jsonl", "独立客户端对照.jsonl", "同题指纹.jsonl"]:
        for line, r in rows(PREVIOUS / filename):
            body = r.get("body", r.get("request"))
            pair = r.get("condition", r.get("case"))
            messages = body["messages"]
            result = {"file": filename, "line": line, "group": r["group"], "condition": pair,
                      "rep": r.get("rep"), "tools_declared": "tools" in body,
                      "has_tool_history": any(m["role"] == "tool" for m in messages),
                      "canonical_body_sha256": canonical_digest(body),
                      "canonical_messages_sha256": canonical_digest(messages),
                      "response_format": body.get("response_format"), "http": r.get("http"),
                      "error": r.get("error"), "text": r.get("text"), "finish": r.get("finish"),
                      "transport": r.get("transport"), **usage_fields(r)}
            if r.get("normalized_response"):
                result["normalized_message_content"] = r["normalized_response"]["message"]["content"]
            if pair == "PRIOR_S":
                first_round = json.loads((BASE / "证据" / (r["group"] + "-生成实测.json")).read_text())
                matching = next(it for it in first_round["items"] if it["case"] == "S")
                result["matches_first_round_request"] = body == matching["request"]
            found.append(result)
    return found


def summarize(observations):
    fixed = [r for r in observations if r["text"] == "JSON"]
    details = [r for r in fixed if r["reasoning_tokens"] is not None]
    return {"attempts": len(observations), "http_200": sum(r["http"] == 200 for r in observations),
            "no_text": sum(r["text"] is None for r in observations), "literal_JSON": len(fixed),
            "literal_stop": sum(r["finish"] == "stop" for r in fixed),
            "literal_prompt_tokens_sum": sum(r["prompt_tokens"] for r in fixed),
            "literal_completion_tokens_sum": sum(r["completion_tokens"] for r in fixed),
            "literal_completion_histogram": dict(sorted(Counter(r["completion_tokens"] for r in fixed).items())),
            "literal_reasoning_details_present": len(details),
            "literal_reasoning_tokens_sum_among_present": sum(r["reasoning_tokens"] for r in details),
            "literal_residual_histogram_among_present":
                dict(sorted(Counter(r["completion_minus_reasoning"] for r in details).items()))}


def main():
    finals, other = tool_finals(), controls()
    target = [r for r in finals if r["group"] in {"C3", "C4"}]
    replay = [r for r in other if r["condition"] in {"AUTO", "NO_TOOLS", "JSON_MODE", "EXAMPLE", "INLINE"}]
    data = {
        "范围": "工具续评工单含 C3-A 补测。对照保留失败的尝试。空值为缺失；token 来自接口 usage。",
        "哈希": "对照请求和消息哈希对排序后的 JSON 对象计算；trace 中的请求与响应哈希沿用原记录。不同口径的摘要不交叉比较。",
        "真实工具_C3_C4": summarize(target),
        "重放或表达_C3_C4_五种要求对象条件": summarize(replay),
        "以上两类合并": summarize(target + replay),
        "工单明细": finals, "对照明细": other,
        "证据边界": [
            "在 C3/C4 的 21 条真实工具终答中，保存的最后一次 REQUEST.response_text 与 FINAL.text 逐条一致。INLINE 两条脱敏响应的 message.content 也是 JSON。",
            "21 条最终响应 SHA-256 互不相同。哈希覆盖响应，响应 ID、时间等也可能变化；这些差异无法鉴别可见正文是否曾被缓存或替换。",
            "NO_TOOLS 的两次请求仍含工具历史；INLINE 的两次请求仍声明工具。在相同失败系统说明、相同事实表达、同一客户端下，同时去掉两因素的对照尚缺。",
            "PRIOR_S 在两个组均与首轮同组请求对象相等；ORDER_MINIMAL 同时改变消息、工具和部分生成参数。独立客户端未原样重放一个已失败的完整请求体。",
            "JSON_MODE 的两次请求都带 response_format=json_object，HTTP 200、finish=stop，归档正文仍不是合法 JSON 文本。",
            "归档材料以字段和 SHA-256 为主，缺少可重新解码的完整原始响应字节。从现有字段能定位到 FINAL 解析前，不能排除更早的采集、HTTP 解码、上游网关改写或模型输出。",
            "usage 差值不是对可见正文的独立分词，也不能定位计费、推理实现或身份；缺失的 reasoning_tokens 不作零处理。"
        ]}
    print(json.dumps(data, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
