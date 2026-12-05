# Shot list and bilingual narration / 分镜与双语旁白

144 seconds · Six scenes · 12 seconds per cue · 2026-12-05 (UTC+8).
The voices below are alternative language tracks for a future recording. Both are burned into the silent cut as captions. / 以下中英文为独立配音稿；样片以双语字幕同时呈现。

## 00:00:00–00:00:24  工单登记了多少件？ · How many units were booked?

Use the receipt figure as an exhibit, then put the two visible replies side by side. / 先展示回执对照图，再并列展示两端正文。

**00:00:00–00:00:12**

一张工单已经登记了 82 件货。状态、件数和回执号都写在题里。我们把完全相同的任务交给同一条模型线路两次。

One work order recorded 82 units. The status, quantity and receipt number were all in the prompt. We sent the same task to the same model route twice.

**00:00:12–00:00:24**

打开流式，三项全部答对。关掉流式，正文只剩四个字母 JSON。两次都报 183 个输入 token、21 个输出 token。

Streaming returned all three values. With streaming off, the body was just four letters: JSON. Both calls reported 183 input tokens and 21 output tokens.

Sources / 证据

- [原始工单配对 / Paired request and response records](../reports/2026-12-05/行为与计费反证/盲回执单双流.jsonl)
- [收据图 / Receipt figure](../reports/2026-12-05/行为与计费反证/同题两种交付.png)

## 00:00:24–00:00:48  只改一个开关 · One change across six matched pairs

Show the pair design, then distinguish the five paired successes from the single timeout. / 先呈现配对设计，再逐格区分五对完整响应与一次超时。

**00:00:24–00:00:36**

我们把三张工单分别交给两条线路。每张工单在每条线上各发两次，逐字段核对，只有 stream 的真假值不同。

Three work orders went to two routes. We sent each order twice per route. A field-by-field comparison found only one change: the Boolean value of stream.

**00:00:36–00:00:48**

六次流式全部正确。六次非流式，五次只回 JSON，一次读取超时。换一个客户端保存原始响应，也能看到那四个字母。

All six streamed answers were correct. Five non-streamed calls returned only JSON and one timed out. A separate HTTP client also captured the four letters in a raw response.

Sources / 证据

- [业务样本与两个客户端 / Business cases and independent HTTP check](../reports/2026-12-05/行为与计费反证/技术反证报告.en.md)
- [中文技术报告 / Chinese technical report](../reports/2026-12-05/行为与计费反证/技术反证报告.md)

## 00:00:48–00:01:12  正文之外，账本发生了什么？ · What happened in the ledger?

Use the local trace figure and contrast the two database end states. / 使用本地工具轨迹图，随后对照两轮数据库终态。

**00:00:48–00:01:00**

另一组测试真的执行了本地工具。到货 37 件，损坏 8 件，应当入库 29 件。每次都用同样初始状态的新测试账本。

A separate test actually ran local tools. Of 37 units received, eight were damaged, leaving 29 to book. Every run started with a fresh test ledger in the same state.

**00:01:00–00:01:12**

特殊线路前两次都入库 29 件。第三次却读了九条无关的合成登录事件，没有写入。三次最后的正文竟然一模一样。

The special route booked 29 on each of its first two runs. On the third it read nine unrelated synthetic login events and made no write. All three final replies were identical.

Sources / 证据

- [工单执行图 / Execution figure](../reports/2026-12-05/工具续评/同一工单的两次执行.png)
- [工具实验与离线复核 / Tool trials and offline checks](../reports/2026-12-05/工具续评/技术续评.en.md)
- [中文技术续评 / Chinese tool report](../reports/2026-12-05/工具续评/技术续评.md)

## 00:01:12–00:01:36  可见正文已经超过上限 · The visible answer exceeded the cap

Build a three-row bar chart from independent counts. Separate the visible-text count from the service’s reported usage. / 绘制三条横柱，分清可见正文复算与服务自报。

**00:01:12–00:01:24**

在不同型号标签的一条线路上，我们把输出上限设为 8 个 token，请它用空格列出 1 至 40。它把四十个数字全写了出来。

On a route with a different model label, we set the output limit to eight tokens and asked for 1 through 40, separated by spaces. All forty numbers were printed.

**00:01:24–00:01:36**

只数用户能看到的正文，所标型号的原厂分词器就数到了 79。接口报 106。即使完全不算不可见推理，正文也已经超限。

The advertised model’s publisher tokenizer counted 79 tokens in the visible text alone. The service reported 106. The delivered answer exceeded the cap even before counting any hidden reasoning.

Sources / 证据

- [K8 原题回执 / K8 original request and response](../reports/2026-12-05/证据/扩展实测.json)
- [原厂分词复算 / Publisher-tokenizer recount](../reports/2026-12-05/行为与计费反证/原厂分词复算.json)

## 00:01:36–00:02:00  谁记下了这 248 个单位？ · Where did 248 input units come from?

Show the saved attribution figure, then isolate the change in the instruction field with the other 280 units fixed. / 展示归因图，再固定其余 280 项对照指令字段。

**00:01:36–00:01:48**

同一道审计题，用户只发送一条消息，两条线路都报 528 个输入单位，其中 248 记在指令字段。显式传空字符串，结果没变。

For one audit task, the caller sent only a user message. Both routes reported 528 input units, including 248 under instructions. An explicitly empty instruction string changed neither figure.

**00:01:48–00:02:00**

改填 19 字符的标记，指令用量变为 9，总输入降至 289。其余 280 始终不变。回包没有展示默认 248 所对应的文本。

A 19-character marker brought instruction usage down to nine and total input to 289. The other 280 units stayed fixed. The responses did not reveal the text behind the default 248.

Sources / 证据

- [归因图 / Attribution figure](../reports/2026-12-05/三路代码审计/指令字段对照.png)
- [四种字段条件 / Four instruction conditions](../reports/2026-12-05/三路代码审计/公众稿.en.md)
- [中文解读 / Chinese account](../reports/2026-12-05/三路代码审计/公众稿.md)

## 00:02:00–00:02:24  证据能回答到哪一步？ · What can the evidence establish?

End on the independent checks and their inference boundary. Keep links in the storyboard, off the video frame. / 以独立核验方法及归因边界收尾；链接仅放在分镜文档中。

**00:02:00–00:02:12**

每个问题都要对到一种证据。检查交付，看原始响应；判断是否入库，看本地数据库；核对可见长度，重新分词。

Each question has a corresponding check. Inspect the raw response for delivery, the local database for a booking, and an independent tokenization for visible length.

**00:02:12–00:02:24**

这些回执能证明本次样本里发生了什么。后台用了哪款模型、哪一层产生了默认计量，仍需独立的上游记录才能回答。

These records establish what happened in the sampled requests. Identifying the backend model or the layer responsible for default metering still requires independent upstream evidence.

Sources / 证据

- [技术主报告 / Main technical report](../reports/2026-12-05/技术报告.en.md)
- [中文主报告 / Chinese main technical report](../reports/2026-12-05/技术报告.md)
