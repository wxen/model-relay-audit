"""离线复算。环境安装 tokenizers==0.22.2、Jinja2==3.1.6、deepseek-recipe==0.2.0 后，
执行 python 原厂分词复核.py。所需词表、模板与许可证均随附，运行不请求网络。"""

import gzip
import hashlib
import json
from importlib.metadata import version
from pathlib import Path

import deepseek_recipe as recipe
from jinja2.sandbox import ImmutableSandboxedEnvironment
from tokenizers import Tokenizer


HERE = Path(__file__).resolve().parent
EVIDENCE = HERE.parent
ARTIFACTS = HERE / "原厂分词器"
REVISION = "08c8657f02291e11b6f6b63e0e16014f8e748518"
REPOSITORY = "https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1017"
HASHES = {
    "tokenizer.json": "c90dfa01249db1be4245780a052ede752e1361c612ac6d08e2bdada7d599476b",
    "tokenizer_config.json": "6ac8c8dc065ed118161d02dd532749ae3f52c243deac27872134fae2f50d8547",
    "chat_template.jinja": "95b7033a693b321ceaefb6f89ad07d1e0cf2b095305711f934a4ac649456739d",
    "LICENSE": "f2c6c602815669d292889e5be8c802f2ed950653b77999b1584e8e6aed25d040",
}


def read_artifacts():
    blobs = {}
    for name, expected in HASHES.items():
        if name == "tokenizer.json":
            blob = gzip.decompress((ARTIFACTS / (name + ".gz")).read_bytes())
        else:
            blob = (ARTIFACTS / name).read_bytes()
        if hashlib.sha256(blob).hexdigest() != expected:
            raise ValueError(f"附件校验失败 {name}")
        blobs[name] = blob
    return blobs


def json_lines(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def collect_samples():
    for name in ("C2-生成实测.json", "扩展实测.json"):
        path = EVIDENCE / "证据" / name
        for row in json.loads(path.read_text())["items"]:
            if row["group"] == "C2":
                yield path, "C2", row["case"], None, row["request"], row["content"], row["usage"]

    path = EVIDENCE / "工具续评" / "同题指纹.jsonl"
    for row in json_lines(path):
        if row["group"] == "C2":
            yield path, "C2", f"{row['case']}.{row['rep']}", None, row["request"], row["text"], row["usage"]

    # 工具轨迹对调用参数、回填和结果作过摘要，最终消息列表与序列化形式不完整。
    for path in sorted((EVIDENCE / "工具续评" / "evidence").glob("C2-*-trace.jsonl")):
        for row in json_lines(path):
            if row["type"] == "REQUEST" and row.get("status") == 200:
                yield path, "C2", f"step.{row['step']}", None, None, row["response_text"], row["usage"]

    for path in (HERE / "盲测回执.jsonl", HERE / "盲测放宽上限.jsonl"):
        for index, row in enumerate(json_lines(path), 1):
            if row.get("group") not in {"C2", "R"} or row.get("status") != 200 or not row.get("usage"):
                continue
            if isinstance(row.get("visible"), str) and isinstance(row.get("body"), dict):
                yield path, row["group"], row["case"], index, row["body"], row["visible"], row["usage"]


def count_sample(tokenizer, template, path, group, case, line, request, body, usage):
    def count(text):
        return len(tokenizer.encode(text, add_special_tokens=False).ids)

    visible = count(body)
    completion = usage["completion_tokens"]
    reasoning = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens")
    result = {
        "source": str(path.relative_to(EVIDENCE)),
        "source_line": line,
        "group": group,
        "case": case,
        "visible_characters": len(body),
        "visible_output_tokens": visible,
        "visible_sha256": hashlib.sha256(body.encode()).hexdigest(),
        "reported_prompt": usage["prompt_tokens"],
        "reported_completion": completion,
        "reported_reasoning": reasoning,
        "completion_minus_visible": completion - visible,
        "completion_minus_visible_minus_reported_reasoning": (
            completion - visible - reasoning if reasoning is not None else None
        ),
    }
    if request is None:
        result["template_unavailable"] = "轨迹只有请求哈希及摘要，未复算完整请求。空正文的工具消息还可能携带函数调用。"
        return result

    messages = request["messages"]
    result["request_model"] = request["model"]
    msg_bytes = json.dumps(messages, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    result["messages_sha256"] = hashlib.sha256(msg_bytes).hexdigest()
    limit = request.get("max_tokens")
    result["requested_max_tokens"] = limit
    result["visible_minus_requested_limit"] = visible - limit if limit is not None else None
    result["requested_thinking"] = request.get("thinking")
    result["requested_reasoning_effort"] = request.get("reasoning_effort")
    result["message_roles"] = [m["role"] for m in messages]
    if request.get("tools") or request.get("response_format") or not all(isinstance(m.get("content"), str) for m in messages):
        result["template_unavailable"] = "模板复算限定纯文本对话。本条包含工具或其他序列化约束，仅核对可见输出。"
        return result
    result["individual_message_text_tokens"] = [count(m["content"]) for m in messages]
    result["sum_individual_message_text_tokens"] = sum(result["individual_message_text_tokens"])
    result["input_templates"] = {}
    for mode in ("chat", "thinking"):
        args = {"messages": messages, "thinking_mode": mode, "add_generation_prompt": True}
        if "reasoning_effort" in request:
            args["reasoning_effort"] = request["reasoning_effort"]
        rendered = template.render(**args)
        total = count(rendered)
        result["input_templates"][mode] = {
            "tokens": total,
            "reported_minus_template": usage["prompt_tokens"] - total,
            "rendered_utf8_sha256": hashlib.sha256(rendered.encode()).hexdigest(),
        }
    # 两个服务商的别名在此仅用于选择同一公开编码参考；不能由本地选择反推上游。
    version_ref = recipe.ModelVersion.DeepseekV41Flash
    options = recipe.ConversionOptions().with_model_alias(request["model"], version_ref)
    protocol = recipe.ChatCompletionRequest(request).convert(options)
    native = recipe.DeepseekV41Encoding().render_conversation(protocol.conversation).prompt
    native_hash = hashlib.sha256(native.encode()).hexdigest()
    result["public_protocol_reference"] = {
        "tokens": count(native),
        "rendered_utf8_sha256": native_hash,
        "reported_minus_reference": usage["prompt_tokens"] - count(native),
        "identical_jinja_modes": [
            mode for mode, item in result["input_templates"].items() if item["rendered_utf8_sha256"] == native_hash
        ],
    }
    return result


def paired_blind_inputs(rows, filename):
    cases = {}
    for row in rows:
        if Path(row["source"]).name == filename:
            same_case = cases.setdefault(row["case"], {})
            if row["group"] in same_case:
                raise ValueError(f"盲题存在重复成功记录，需逐条匹配：{row['group']}/{row['case']}")
            same_case[row["group"]] = row

    pairs = []
    for case, sides in sorted(cases.items()):
        if not {"C2", "R"}.issubset(sides):
            continue
        c, r = sides["C2"], sides["R"]
        if c["messages_sha256"] != r["messages_sha256"]:
            raise ValueError(f"盲题 {case} 两侧题面不同")
        pairs.append({
            "case": case,
            "messages_sha256": c["messages_sha256"],
            "C2_reported_prompt": c["reported_prompt"],
            "R_reported_prompt": r["reported_prompt"],
            "C2_minus_R": c["reported_prompt"] - r["reported_prompt"],
            "C2_minus_chat": c["input_templates"]["chat"]["reported_minus_template"],
            "R_minus_chat": r["input_templates"]["chat"]["reported_minus_template"],
            "C2_minus_thinking": c["input_templates"]["thinking"]["reported_minus_template"],
            "R_minus_thinking": r["input_templates"]["thinking"]["reported_minus_template"],
            "C2_minus_protocol_reference": c["public_protocol_reference"]["reported_minus_reference"],
            "R_minus_protocol_reference": r["public_protocol_reference"]["reported_minus_reference"],
        })
    return pairs


def main():
    blobs = read_artifacts()
    tokenizer = Tokenizer.from_buffer(blobs["tokenizer.json"])
    env = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True, extensions=["jinja2.ext.loopcontrols"])
    template = env.from_string(blobs["chat_template.jinja"].decode())
    rows = [count_sample(tokenizer, template, *sample) for sample in collect_samples()]
    result = {
        "model_reference": "DeepSeek-V4.1-Flash-1017",
        "alias_source": "https://api-docs.deepseek.com/quick_start/pricing/",
        "revision": REVISION,
        "dependencies": {name: version(name) for name in ("tokenizers", "Jinja2", "deepseek-recipe")},
        "protocol_reference": "https://github.com/deepseek-ai/deepseek-recipe",
        "artifacts": {
            name: {
                "url": f"{REPOSITORY}/resolve/{REVISION}/{name}",
                "bytes_uncompressed": len(blob),
                "sha256_uncompressed": HASHES[name],
            }
            for name, blob in blobs.items()
        },
        "method": [
            "可见正文按原始字符串独立编码，保留空格和标点，不附加起止、角色或思考标记。",
            "每条消息的正文也分别编码后求和，以便与完整模板比较。总和不包含角色标记。",
            "完整请求用固定仓库的 Jinja 聊天模板渲染，add_generation_prompt=True；BOS 与角色、思考控制标记由模板生成，编码器不再增添特殊标记。",
            "chat 对应 thinking_mode='chat'，thinking 对应 thinking_mode='thinking'；均按仓库模板默认推理强度，除非请求明示。请求未指定思考模式时，两列仍只是对照。",
            "另将每份完整、纯文本请求输入官方公开协议转换库 deepseek-recipe 0.2.0，显式把所报别名映射到 V4.1-Flash，按原请求里的思考设置渲染。与两种 Jinja 渲染逐字节比较。该库不做模型推理。",
            "R 为独立商业托管服务；使用与 C2 同一公开分词器作为对照，并不认证 R 使用 1017 权重或模板。",
            "盲测分两批配对。主批上限 320、未指定 reasoning_effort；扩展批上限 1536 并明确指定 reasoning_effort='none'，两个设置同时变更。扩展批包含 R 九题、C2 四题。",
            "输出与思考分开计量。缺失的 reasoning_tokens 保留 null，未把工具参数、协议标记或不可见文本算作可见正文。",
            "固定公开仓库的分词结果可离线复核。网关实际权重、消息模板、分词器和账单归属仍需独立凭据。",
        ],
        "count": len(rows),
        "paired_blind_inputs": paired_blind_inputs(rows, "盲测回执.jsonl"),
        "paired_expanded_limit_inputs": paired_blind_inputs(rows, "盲测放宽上限.jsonl"),
        "rows": rows,
    }
    (HERE / "原厂分词复算.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(f"复算 {len(rows)} 条，已写入原厂分词复算.json")


if __name__ == "__main__":
    main()
