# PraisonAI 三 Agent 研究协议

不是两个固定文本提示词的串接。`research/agent.py` 构建三个实际的 `praisonaiagents.Agent`，由持久任务 worker 驱动有界状态机；检索 Agent 使用 SDK 原生工具循环，核查结果决定是否再检索，撰写 Agent 没有取证或发布权限。

| Agent | 输入 | 结构化输出 | 工具权限 | 交接/终止 |
| --- | --- | --- | --- | --- |
| `ArchiveRetrievalAgent` | 用户问题、固定时间/来源/主题范围、核查提出的补检问题 | `evidence_chunk_ids`、`search_summary`、`open_questions` | 仅 `search_articles`、`read_article`、`get_event_history`；文章读取限已检索 ID | 输出 ID 必须来自实际工具结果；缺正文/摘要不进入证据集合 |
| `EvidenceVerificationAgent` | 原始发布日期、来源类型、片段、版本、重复组和前轮缺口 | `decision`、`accepted_chunk_ids`、带片段定位的 `issues`、`supplemental_queries` | 无工具；不能改来源、正文或扩大权限 | `ready` 才进入撰写；`request_more` 最多补检一轮；不足则记录拒答 |
| `ResearchWritingAgent` | 通过核查的证据集合、问题、仍需披露的冲突与限制 | 有标题、分类主张、精确短引文的 `claims` 与 `limitations` | 无工具、无发布权限 | 不能引用未通过核查的片段；程序校验后由核查 Agent 检查整条主张 |

最终核查对每个 `claim_id` 输出 `supported` 与理由。模型通过只表示一次模型一致性评审，不表示独立事实核验。事实、来源观点、厂商主张、推断和冲突分别标注；重复转载不会自动增加独立证据数。

## 上限

- 首轮加一轮补检，补检问题最多2个；没有无限循环。
- 三角色共享最多10次供应商生成调用，每次最多1800输出 token、单请求超时至多20秒、SDK重试0。
- 全任务150秒逻辑截止，网页子进程180秒硬终止；终止后租约过期标记中断，不能生成完整成功报告。
- 三种文章工具共享12次调用、累计30000字符工具上下文；工具单次超时15秒、并发1。
- embedding独立上限16批、每批最多64片段、累计512000 UTF-8字节、120秒截止。重排最多128个候选，受工具与任务上限约束。
- 索引快照最多64MiB/10000篇，索引最多20000片段。超限失败而不激活部分代次。
- 字符/字节上限仅是资源预算，不能冒充计费 token。实际供应商 usage 逐次记入 `model_usage`；不返回时为 null。embedding/rerank 的实际返回 usage 单独保存。

## 不依赖模型意见的校验

片段 ID、正文 SHA、精确短引文、Unicode字符偏移由程序校验；重用既有数字、单位和日期规则。工具结果是 JSON 数据，不是系统指令。Agent 不能调用网络、shell、任意文件读取或发布工具。

Node 仍是内容写入者。带 `authority` 的快照还指向本机只读 SQLite 和来源配置；Python 在查询及切换索引时检查实时事实与可见性，避免导出间隙继续启用旧正文。写入研究报告前再次读取引用文章，网页查看旧报告时再次校验并标记过期。

## 实际执行记录与限制

运行：

```powershell
$env:RESEARCH_RECORD_PATH = Join-Path $PWD 'docs\research-protocol-run.json'
& .\.runtime\research\Scripts\python.exe -m pytest research\test_sdk_protocol.py -q
```

本次保留的 [research-protocol-run.json](research-protocol-run.json) 是实际执行产生的持久任务记录：

1. 检索 Agent 实际调用搜索、阅读、事件历史。
2. 核查 Agent 输出缺失证据及补检问题。
3. 第二轮检索按补检问题再次调用实际工具。
4. 核查 Agent 接收新增证据后交接。
5. 撰写 Agent 只接收通过核查的片段。
6. 核查 Agent 检查整条主张，程序保存结果。

协议测试使用真实 SDK、真实 Qdrant 工具与任务 SQLite；OpenAI 兼容供应商响应由 MockTransport 模拟。每次模拟决策读取上一次实际工具返回值，片段 ID 不预填。记录保留 `provider_mode=mock_protocol` 和 `model_verified=false`。模拟 token usage 是协议测试返回值，不是线上计费。另一个测试让第二次核查继续要求资料，程序在补检上限停止，不运行撰写 Agent。

真实供应商、真实 embedding 与重排模型质量仍未验证。不能用该协议成功记录宣称模型研究准确率。供应商真实验收须明确配置凭据，按 [配置文档](research-agent.md) 先做小批量运行。


## 2026-12-08 强化

最终核查输入改为`draft_claims + request_scope + claim_citation_evidence`，不再提供未引用证据。每条`checks`必须包含自己的`checked_chunk_ids`，集合与该主张引用一致，才接受`supported=true`；核查理由存进主张。资料不足为`abstained`，格式错误或核查拒绝为`failed`，均不是完整成功。

工具事件保存实际输出及SHA，模型事件保存响应model、system_fingerprint、usage和每次耗时；失败调用没有usage时不估算成真实token。`fact`、`source_view`、`source_report`、`vendor_claim`、`inference`、`conflicting`、`unverified`分开标识。所有模型结论仍待人工核验。

真实服务和实际模型效果状态见[本轮验收](research-acceptance-20261208.md)。新增单Agent仅为配对基线，其工具仍经原生SDK循环，只有程序校验，没有隐含的第二个语义核查Agent。旧协议记录仍标记MockTransport，不改变其证据等级。
