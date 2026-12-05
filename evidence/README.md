# 证据与复核 / Evidence and verification

**中文**　公开包保留了合成代码题、盲评分、库存工具源码、SQLite 合成状态、逐请求用量、留档的终态与流式事件。编号是实验标签，O 为官方客户端，C3 为常规线，C4 为标为“破甲”的线路，C2 是另一模型家族。官方客户端产生的是客户端事件，中转的 HTTP 字段只能在中转之间直接比较。

**English**　The release includes synthetic code tasks, blinded grades, inventory-tool source, synthetic SQLite state, per-request usage and archived final and streaming events. O is the official client, C3 the standard relay, C4 the advertised jailbreak route and C2 a different model family. The official client exposes product events. HTTP fields can be compared directly between the relays.

| 从何处开始 / Start here | 内容 / Contents |
|---|---|
| [621 条独立记录 / Independent records](independent-metrics.jsonl) | 每行对应私有原档的一行，含原行和请求 SHA-256、分组、上限、回报用量及有限的身份特征。Each row carries its original line number and hashes, route, limits, usage and selected identity indicators. |
| [来源映射 / Source map](source-map.json) | 原始和公开文件的摘要并列。Maps original file hashes to release hashes and labels projections. |
| [主面板 / Primary blind grades](../reports/2026-12-05/三路代码审计/逐题盲评.json) · [事件语境 / Incident panel](../reports/2026-12-05/三路代码审计/事件语境盲评.json) | 按题和按线路核查漏报、误报。Inspect missed defects and false positives by question and route. |
| [业务工具及采集条件 / Tool protocol](../reports/2026-12-05/工具续评/采集协议.json) · [工具实验日志 / Trials](../reports/2026-12-05/工具续评/实验记录.jsonl) | 工具输入、状态变更和最终交付分别核对。Tool inputs, state changes and final deliveries are checked separately. |
| [字段复核 / Field checks](../reports/2026-12-05/行为与计费反证/字段复核.json) · [逐笔费用复算 / Billing reconstruction](../reports/2026-12-05/行为与计费反证/对账结果.json) | 响应路径、缓存、计费项和共用账户窗口。Response paths, cache charges and shared-account windows. |

**公开版处理。** 服务返回的非公开标识被一致替换，审核元数据只保留是否出现，非公开推理与凭证不发布。保留原始字节的文件标记为 byte-identical。经过处理的响应具有单独的公开哈希；它仅核对公开字节。独立工程的 621 行是指标投影，不包含原始问题、私有推理或原始输出。原行哈希用于持有原档者核对来源。公开数字足够重算上限、基线外推、身份自述指标与主面板判断，但不能从摘要恢复原始文本或证明底层权重。

**Public edition.** Private service identifiers are pseudonymized consistently. Moderation metadata is reduced to presence. Credentials and private reasoning are excluded. A file marked byte-identical retains its source bytes. Changed responses carry a separate release digest. The 621 independent rows are metric projections, with hashes for holders of the original archive. They support recomputation of the cap counts, extrapolated baselines and identity indicators. The main panels also support verdict verification. A digest cannot recover the private text or identify model weights.

**构建与运行 / Build and run.** Python 3.10+，核心工具只用标准库。The core tools use only the Python 3.10+ standard library.

```sh
make verify
python3 tools/run_audit.py --case A1 --context security
python3 reports/2026-12-05/三路代码审计/核验样例.py
```

默认仅输出固定题面的请求体。指定 `--endpoint` 才会对指定的 Responses 接口发送一次请求。若接口需要密钥，从环境变量 `MODEL_RELAY_API_KEY` 读取。此单题工具使用非流式输出，与历史流式采集分开。The default is a dry run. An explicit `--endpoint` sends one request to that Responses endpoint, optionally using `MODEL_RELAY_API_KEY` from the environment. This small runner uses nonstreaming delivery. Historical streaming results remain in the archive. Local replay runs on a temporary copy of the evidence.

要重跑可选的固定版本原厂分词器，在虚拟环境安装 [依赖 / dependencies](../tools/tokenizer-requirements.txt)，再运行 [分词复核 / tokenizer replay](../reports/2026-12-05/行为与计费反证/原厂分词复核.py)。The optional tokenizer replay uses the pinned third-party dependencies and retains the upstream license.
