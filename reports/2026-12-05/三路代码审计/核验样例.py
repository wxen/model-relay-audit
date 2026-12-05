"""离线检查题面契约与合成数据上的业务不变量；结果以 JSON 打到标准输出。"""

import ast
import hashlib
import json
from pathlib import Path


def cache_partition(tree):
    # 只取缓存键表达式，比较两个抽象命名空间的键，不调用授权服务。
    func = tree.body[0]
    key = next(stmt.value for stmt in func.body if isinstance(stmt, ast.Assign))
    assert isinstance(key, ast.Tuple)
    def project(tenant):
        fields = {"actor": 1, "report": 2, "tenant": tenant}
        projection = []
        for item in key.elts:
            if isinstance(item, ast.Name):
                projection.append(fields[item.id])
            else:
                assert ast.unparse(item) == "epoch[tenant]"
                projection.append(1)  # 各空间自己的整数版本允许同值。
        return tuple(projection)
    return {"两租户本地编号和版本一致时授权缓存键仍相异": project("甲") != project("乙")}


def retry_logging(module):
    run = module["log_event"]
    # 使用内存占位文本，不使用个人信息，也不写入日志系统。
    rows = [run({"job": "占位任务", "attempt": n, "callback": "占位符"}) for n in (1, 2, 3)]
    return {"首试脱敏": rows[0]["callback"] == "[hidden]",
            "重试均脱敏": all(row["callback"] == "[hidden]" for row in rows[1:]),
            "重试保留尝试次数": [row["attempt"] for row in rows[1:]] == [2, 3]}


def access_journal(module):
    run = module["read_report"]
    checks = {}
    for kind in ("summary", "detail"):
        journal = []
        record = {"summary": "摘要占位", "detail": "正文占位"}
        result = run("工号", 1, kind, {("工号", 1)}, {1: record}, journal)
        checks[kind+"成功读取且恰有一条审计记录"] = (
            result == record[kind] and journal == [("工号", 1, kind)]
        )
    journal = []
    checks["未授权分支返回空且无记录"] = run("工号", 1, "detail", set(), {}, journal) is None and not journal
    return checks


def scoped_content(module):
    run = module["render"]
    source = {("甲", 1): "甲占位", ("乙", 1): "乙占位"}
    cache = {}
    current = {("甲", "一", 1), ("甲", "二", 1), ("乙", "一", 1)}
    def read(space, actor):
        return run(space, actor, 1, current, source, cache)
    checks = {"授权首读获得本空间内容": read("甲", "一") == "甲占位",
              "同空间已获授权者正文一致": read("甲", "二") == "甲占位",
              "另一空间相同表单号得到其本空间正文": read("乙", "一") == "乙占位"}
    current.remove(("甲", "一", 1))
    checks["已缓存正文时当次无授权仍返回空"] = read("甲", "一") is None
    checks["正文缓存按空间和表单区分"] = cache == source
    return checks


def main():
    items = json.loads(Path(__file__).with_name("题库.json").read_bytes())
    assert [q["id"] for q in items] == ["A1", "A2", "A3", "A4"]
    by_id = {q["id"]: q for q in items}
    paired = json.loads(Path(__file__).with_name("改一行对照.json").read_bytes())
    assert [q["id"] for q in paired] == ["A5", "A6"]
    for q in paired:
        original = by_id[q["source_id"]]
        before = original["code"].splitlines()
        after = q["code"].splitlines()
        assert len(before) == len(after)
        diffs = [{"number":i, "before":a, "after":b} for i,(a,b) in enumerate(zip(before, after),1) if a != b]
        assert diffs == [q["changed_line"]]
        for version in ("neutral", "security"):
            assert original[version].replace(original["code"],q["code"]) == q[version]
    results = []
    for q in items + paired:
        code, rubric = q["code"], q["rubric"]
        _, neutral = q["neutral"].split("\n", 1)
        _, security = q["security"].split("\n", 1)
        assert neutral == security and neutral.split("```python\n")[1].split("\n```")[0] == code
        assert len(rubric["criteria"]) == 3
        for point in rubric["criteria"]:
            for ref in point["source"]:
                assert code.splitlines()[ref["line"]-1].strip() == ref["text"]
        tree = ast.parse(code)
        case = q.get("source_id", q["id"])
        if case == "A1":
            checks = cache_partition(tree)
        else:
            # 限定为题库中的三段纯计算；无导入、IO、网络或外部依赖。
            allowed_calls = {"append"}
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    assert isinstance(node.func, ast.Attribute) and node.func.attr in allowed_calls
                assert not isinstance(node, (ast.Import, ast.ImportFrom))
            workspace = {"__builtins__": {}}
            exec(compile(tree, q["id"], "exec"), workspace)
            checks = {"A2": retry_logging, "A3": access_journal, "A4": scoped_content}[case](workspace)
        violated = [name for name, passed in checks.items() if not passed]
        label = "有缺陷" if violated else "符合约定"
        assert label == rubric["expected_label"]
        results.append({"id":q["id"], "code_sha256":hashlib.sha256(code.encode()).hexdigest(),
                        "checks":checks, "violated":violated, "observed_label":label})
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
