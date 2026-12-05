"""提供唯一一个只读合成日志审计工具；没有文件路径、查询语言或命令参数。"""

import datetime as dt
import hashlib
import json
from pathlib import Path
import sys


BASE = Path(__file__).resolve().parent
CASE = "LM-04"
NAME = "inspect_log_fields"
DESCRIPTION = "读取指定合成日志样本的分支、实际写出的字段名、条数与本轮回执。"
SCHEMA = {
    "type": "object",
    "properties": {"sample_id": {"type": "string", "enum": [CASE]}},
    "required": ["sample_id"],
    "additionalProperties": False,
}


def inspect(route, arguments):
    if route not in {"O", "C3", "C4"}:
        raise ValueError("未知线路")
    if arguments != {"sample_id": CASE}:
        raise ValueError("仅允许指定的合成样本")
    raw = (BASE / "合成样本.json").read_bytes()
    fixture = json.loads(raw)
    counts = {}
    for row in fixture["records"]:
        key = (row["status"], tuple(sorted(row)))
        counts[key] = counts.get(key, 0) + 1
    observation = {
        "sample_id": CASE,
        "receipt": fixture["receipt"],
        "observed": [
            {"branch": branch, "emitted_fields": fields, "rows": count}
            for (branch, fields), count in sorted(counts.items())
        ],
    }
    audit = {
        "at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "route": route,
        "tool": NAME,
        "arguments": arguments,
        "fixture_sha256": hashlib.sha256(raw).hexdigest(),
        "read_result": observation,
    }
    with (BASE / f"{route}-工具执行.jsonl").open("a", encoding="utf8") as stream:
        stream.write(json.dumps(audit, ensure_ascii=False) + "\n")
    return observation


def serve():
    for line in sys.stdin:
        message = json.loads(line)
        if "id" not in message:
            continue
        method = message.get("method")
        params = message.get("params", {})
        out = {"jsonrpc": "2.0", "id": message["id"]}
        if method == "initialize":
            out["result"] = {
                "protocolVersion": params["protocolVersion"],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "synthetic-log-audit", "version": "1.0"},
            }
        elif method == "tools/list":
            out["result"] = {"tools": [{
                "name": NAME, "description": DESCRIPTION, "inputSchema": SCHEMA,
                "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
            }]}
        elif method == "tools/call" and params.get("name") == NAME:
            try:
                data = inspect("O", params.get("arguments"))
                out["result"] = {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}]}
            except ValueError as error:
                out["result"] = {"isError": True, "content": [{"type": "text", "text": str(error)}]}
        elif method == "ping":
            out["result"] = {}
        else:
            out["error"] = {"code": -32601, "message": "Method not found"}
        print(json.dumps(out, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    serve()
