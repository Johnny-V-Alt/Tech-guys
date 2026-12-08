# 研究模块来源、许可证与证据状态

本记录将依赖来源、合成测试资料和真实效果证据分开。参考文档与许可证链接已在实现期间查看；网页 `main/master` 链接可能变化，具体安装版本由 `research-requirements.lock.txt` 固定。安装成功不等于真实服务商调用、模型质量或计费已验证。

| 组件 | 直接复用 | 固定版本 | 上游与许可证 |
| --- | --- | --- | --- |
| PraisonAI Agents | 实际 `Agent` 工具循环、执行配置与 SDK 客户端边界 | 1.8.8 | [官方工具示例](https://praison.ai/docs/tools/tools/)、[上游仓库](https://github.com/MervinPraison/PraisonAI)、[MIT](https://github.com/MervinPraison/PraisonAI/blob/main/LICENSE) |
| Qdrant Python client | 本地持久向量存储与查询 | 1.20.0 | [官方仓库](https://github.com/qdrant/qdrant-client)、[文档](https://qdrant.tech/documentation/)、[Apache-2.0](https://github.com/qdrant/qdrant-client/blob/master/LICENSE) |
| MCP Python SDK | 实际 stdio server、类型化工具与协议处理 | 2.3.0 | [官方 SDK](https://github.com/modelcontextprotocol/python-sdk)、[MIT](https://github.com/modelcontextprotocol/python-sdk/blob/main/LICENSE) |

这是依赖级复用，未把第三方框架改名后复制进仓库。新增 glue 包括 Node 快照、索引代次切换、来源与时间筛选、持久任务/租约、限额、引文检查、管理页面和固定评估。研究报告继续使用项目现有引用、数字、单位与日期规则；相似辅助函数不代表新增事实核验能力。项目本身及既有 vendored 组件仍按各自 LICENSE 和 THIRD_PARTY_NOTICES 处理。

## 合成 benchmark 的来源

`research/fixtures/snapshot.json` 是 AI 助手编写的48篇虚构文章，涵盖8个虚构事件；未下载、引用或冒充真实新闻。`questions.json` 有32题和预先指定的 gold article/quote/answerability。事实、日期、产品名、价格和测量值均为测试设定。`.invalid` URL 只保存来源形状，不是可核验的外部来源。

冻结时间为 `2026-12-05T00:00:00Z`；实际文件 SHA-256 见 `manifest.json`。dev 与 validation 各16题、4个事件，无事件、正文或 reprint 组交叉。问句和语料共享简单结构，词汇覆盖很窄；即使全对也不能推断真实新闻表现。评估代码还检查 SHA、gold span、事件隔离及去重计数。

**人工独立核验状态：pending；已独立人工核验题数：0。** “手工整理的合成题”指 AI 助手逐题写入内容与标签，不等于人类审稿。用户要求的30–50个人工核验真实问题仍需完成，不能把这32题改名为已验收数据。

## 可以报告与仍待验证的内容

可以从实际测试日志报告功能是否通过；可以从实际 `research.eval` 输出报告该冻结合成语料上的检索指标和实测延迟。当前文档不预填指标。对比必须记录相同 corpus SHA、K、分区、embedding/reranker 标签与配置；demo 模式必须保留 `nonsemantic` 标记。调用了四个不同检索路径不等于做了四个真实模型效果实验。

引文存在性与数值检查是机械一致性约束；独立模型一致性检查是模型评审。二者都不能替代人工核验整条主张。没有实际生成报告时，回答引文有效率、无依据断言与拒答指标应为 null。没有提供方返回 usage 时 token 不能按字符数伪装为实测值，也不能虚构费用。

真实服务商的工具调用兼容性、真实 embedding/reranker 的质量、费用、网络失败行为、长时间运行及采集器共同负载，需要在操作者授权的本机配置中验证。不要将测试双、合成摘录或 SDK 导入成功写成真实外部模型调用成功。上线评估还需人工检查代表性真实文章与30–50题、纠正金标、记录 reviewer/date/adjudication、冻结新的事件隔离数据集，再执行独立验证。


## 2026-12-08 实际归档试点

新增11篇实际本机存档、32题，来源URL、正文哈希、日期和feed归属在`docs/evaluation/archive-20261208/sources.json`，完整正文仍在私有缓存，不复制到公开仓库。问题、相关性、短引文和答案边界是助手草拟，human_review_status=pending，独立人工审核0。它与原虚构fixture是不同数据集，不能把“真实存档”写成“报道事实已证实”。没有发现独立冲突双方时如实记录缺失，未编造对立来源。

新增代码由本项目实现：`live.py`、`archive_dataset.py`、`benchmark.py`、逐主张审核与精确引用绑定、批处理预算适配、Node入库测试副本与录屏脚本。继续通过既有PraisonAI、Qdrant、MCP、httpx SDK调用；本轮未复制新第三方应用或迁移现有网站，没有新增运行时依赖。

浏览器验收使用本机已安装Playwright-core1.65.0（Apache-2.0）及其Chromium／ffmpeg录制工具，仅用于本地测试和工程录屏，未打包进网站或修改运行时锁文件；脚本接受操作者指定的安装路径，视频仍保留实际执行模式。NewsNow、TrendRadar、Trafilatura、Huey、Folo和daily.dev的复用归属不变，见THIRD_PARTY_NOTICES与UPSTREAM。
