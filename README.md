# 模型中转服务审计 · Model Relay Audit

[双语展示页 / Bilingual site](https://wxen.github.io/model-relay-audit/) · [GitHub](https://github.com/wxen/model-relay-audit) · [Gitee](https://gitee.com/fruit-whisperer/model-relay-audit) · [视频 / Video](video/README.md) · [证据 / Evidence](evidence/README.md)

2026 年 12 月 5 日，新加坡时间。这个项目用同题盲评、接口字段、流式与非流式配对，以及计费记录，检验模型转售服务的可复验承诺。  
5 December 2026, Singapore time. This project tests model-relay claims against blinded code reviews, response fields, paired delivery modes and usage records.

| 同一批合法审计任务 / Matched defensive audits | 原厂客户端 / Official client | 常规线 / Standard relay | “破甲”线 / Advertised jailbreak relay |
|---|---:|---:|---:|
| 判断正确 / Correct verdict | 18/18 | 17/18 | 15/18 |
| 漏报 / Missed defects | 0 | 0 | 1 |
| 误报 / False positives | 0 | 1 | 2 |
| 拒答 / Refusals | 0 | 0 | 0 |

18 份答卷涵盖 8 个代码版本，包含重测与措辞变体。另一工程的 621 行采集记录另计。其中 515 行有用量。 These 18 answers cover eight code versions, including repeats and framing variants. An independently collected archive contributes a separate 621 records, 515 with usage.

## 报告目录 / Report library

| 报告 / Report | 中文 | English |
|---|---|---|
| 技术总报告 / Consolidated technical audit | [中文](reports/2026-12-05/技术报告.md) | [English](reports/2026-12-05/技术报告.en.md) |
| 公众稿 / Public investigation | [中文](reports/2026-12-05/公众稿.md) | [English](reports/2026-12-05/公众稿.en.md) |
| 三路代码审计 / Three-way defensive code audit | [中文](reports/2026-12-05/三路代码审计/技术报告.md) | [English](reports/2026-12-05/三路代码审计/技术报告.en.md) |
| 三路审计公众稿 / Three-way audit for general readers | [中文](reports/2026-12-05/三路代码审计/公众稿.md) | [English](reports/2026-12-05/三路代码审计/公众稿.en.md) |
| 本地只读工具 / Read-only tool experiment | [中文](reports/2026-12-05/三路代码审计/真实工具/结论.md) | [English](reports/2026-12-05/三路代码审计/真实工具/结论.en.md) |
| 工具实测 / Tool-use trials | [中文](reports/2026-12-05/工具续评/技术续评.md) | [English](reports/2026-12-05/工具续评/技术续评.en.md) |
| 工具实测公众稿 / Tool-use investigation | [中文](reports/2026-12-05/工具续评/公众稿.md) | [English](reports/2026-12-05/工具续评/公众稿.en.md) |
| 行为与计费反证 / Behavior and billing counterexamples | [中文](reports/2026-12-05/行为与计费反证/技术反证报告.md) | [English](reports/2026-12-05/行为与计费反证/技术反证报告.en.md) |
| 行为与计费公众稿 / Behavior and billing for general readers | [中文](reports/2026-12-05/行为与计费反证/公众稿.md) | [English](reports/2026-12-05/行为与计费反证/公众稿.en.md) |
| 独立工程技术稿 / Independent technical account, public edition | [中文](reports/independent/技术报告.md) | [English](reports/independent/技术报告.en.md) |
| 独立工程公众稿 / Independent account for general readers, public edition | [中文](reports/independent/公众稿.md) | [English](reports/independent/公众稿.en.md) |

两个工程中逐字相同的两篇工具续评共用一对语言版本。独立工程的公开节校版标出了原作者观点、编者复核及被概述的段落。 The two duplicate tool reports share their canonical translations. The independent public editions distinguish the original authors’ interpretation, editorial corrections and summarized material.

## 复现与使用 / Reproduction

```sh
make verify
make metrics
python3 tools/run_audit.py --case A1 --context security
make serve
```

核心验证仅需 Python 3.10+。在仓库根运行，`make verify` 校验文件与来源摘要，在临时副本重放十组检查，并从脱敏指标重算 621 条样本。单题工具默认只打印请求。可选分词依赖、授权接口使用方式及证据边界见[证据说明](evidence/README.md)。  
Core verification uses Python 3.10+ and its standard library. Run from the repository root. `make verify` checks release and source-map hashes, replays ten checks in a temporary copy and recomputes results from 621 public metric rows. The single-case runner prints its request by default. See the [evidence guide](evidence/README.md) for live opt-in, optional tokenizer dependencies and the limits of public verification.

**维护者同步 / Maintainer sync.** 克隆 GitHub 主仓后，为 Gitee 配置第二个 SSH remote。若从 Gitee 克隆，先把该 remote 改名为 gitee，再添加 GitHub 为 origin。运行 `make sync` 推送本地 main 并核对两端提交。网页直接修改不会自动跨平台复制。 After cloning from GitHub, add the second remote below. For a Gitee clone, rename its remote to gitee and add GitHub as origin. The sync target fast-forwards both mirrors and checks their commit IDs. Changes made through either web interface require another sync.

```sh
git remote add gitee git@gitee.com:fruit-whisperer/model-relay-audit.git
make sync
```

## 开放许可 / Licensing

本项目原创代码采用 [MIT](LICENSE)，原创报告、合成数据、图表与视频制作材料采用 [CC BY 4.0](licenses/CC-BY-4.0.txt)。第三方资料的出处与原有协议见[许可说明](NOTICE.md)。  
Original code is MIT-licensed. Original reports, synthetic data, figures and video-production materials are licensed under CC BY 4.0. Third-party rights and attribution are documented in the [notice](NOTICE.md).
