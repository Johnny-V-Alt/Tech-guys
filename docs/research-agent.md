# 本地归档研究模块

研究模块面向已经采集的文章：给问题设置日期、来源和主题范围，检索可追溯片段，保存任务过程与带引文的结果。它不代替采集器，也不保证覆盖互联网。页面入口是 `/research`，管理接口是 `/api/admin/research`，沿用现有本机管理员会话。网页写操作沿用 `x-tech-action` 与同源检查。

## 数据与执行边界

```mermaid
flowchart LR
    UI[研究页 /research] --> API[Node 管理接口]
    DB[(原有内容 SQLite)] --> API
    API --> SNAP[原子替换的只读文章快照]
    API --> CLI[固定参数 Python CLI]
    CLI --> TASK[(独立任务 SQLite)]
    CLI --> INDEX[本地 Qdrant 索引代次]
    SNAP --> INDEX
    CLI --> AGENT[PraisonAI 工具循环]
    AGENT --> TOOLS[search / read / history]
    TOOLS --> INDEX
    AGENT --> CHECK[引文与数值规则 + 单独模型一致性检查]
    CHECK --> TASK
    MCP[MCP stdio 客户端] --> CLI
```

Node 继续持有文章库与来源配置的事实写入权；Python 只读取导出的快照，写自己的索引、任务与检查点。索引可以删除后从快照重建，不能反向覆盖正文、来源状态或人工关系。Node 导出时保留原始发布日期及精度、正文状态、启用来源、主题、事件和去重组。

新增研究库采用幂等 CREATE TABLE 初始化（`research/tasks.py`）；不迁移或覆盖旧内容表。任务、事件、租约和报告保存在独立库。

`research/retrieval.py` 按正文哈希和字符范围生成稳定片段标识。构建使用文件锁；完整代次写好后再原子切换 `CURRENT`。未变片段及相同 embedding 配置的向量可以复用；模型、版本或维度变化应重新构建。每次读取重新检查快照，停用来源、删除文章和已改正文不会继续成为当前证据。旧代次为诊断保留，不是当前事实库。

| 模式 | 实际行为 | 所需配置 |
| --- | --- | --- |
| `keyword` | 本地词项检索 | 无模型 |
| `vector` | Qdrant 余弦向量检索 | 显式 embedding provider |
| `hybrid` | 关键词与向量排名做 RRF 融合 | 显式 embedding provider |
| `rerank` | 融合候选后重新评分 | embedding 与 reranker |

`HashDemoEmbedding` 和 `LexicalDemoReranker` 只用于显式离线演示，分别是词项哈希和词项重合度。它们不提供语义理解。真实适配器使用管理员预先配置的 endpoint/model/key；工具输入不能改变服务地址。

## 生命周期与资源

`data/research/research.sqlite` 保存请求、状态、尝试次数、事件日志、检查点和报告。状态包括 `queued`、`running`、`succeeded`、`abstained`、`failed`、`needs_configuration`、`interrupted`。单个研究 worker 使用数据库租约和定期心跳，过期任务标记为中断；可重试任务重新排队。检查点用于审计和安全重试，不代表能从中间一条外部模型响应精确续跑。外部请求中断后，提供方是否已计费可能未知。

研究 worker 与采集器使用独立 Python 环境和任务资源。研究任务一次最多一个 worker；不会把长期模型工作放进采集器串行队列。它们仍共享电脑的 CPU、内存和磁盘，因此本机负载会互相影响。模型调用数、工具调用数、上下文字符数、每次输出 token 和总执行时间由研究适配器限制；这些限额不等于实际费用。

引文记录 article/chunk ID、正文哈希与版本、原文 URL、原始日期、原文短引文、Unicode 字符偏移。程序检查引文、数字、单位和日期，真实 PraisonAI 执行另做模型一致性检查。来源报道、厂商声明、推断、冲突与未核验信息分别标记；模型一致性检查仍不是独立事实核验。正文缺失或来源摘要的能力范围必须显式保留。

## 安装与本机配置

从项目根目录执行：

```powershell
& .\research-setup.ps1 -PythonExecutable python
$researchPython = Join-Path $PWD '.runtime\research\Scripts\python.exe'
& $researchPython -m pip check
```

锁定依赖在 `research-requirements.lock.txt`，包括 `praisonaiagents==1.8.8`、`qdrant-client==1.20.0` 和 `mcp==2.3.0`。安装需要下载 Python 包的网络权限与项目目录写权限；离线关键词运行不需要模型凭据。网站可通过 `RESEARCH_PYTHON` 指定已准备好的独立解释器。

真实生成需要明确选择 `praisonai` 并在启动网站的本机终端设置：

```powershell
$env:RESEARCH_LIVE = '1'
$env:RESEARCH_MODEL = 'replace-with-your-plain-model-id'
# 仅当提供方需要兼容地址时设置：
$env:OPENAI_BASE_URL = 'https://your-provider.example/v1'
$researchSecret = Read-Host 'API key（只在本机终端输入）' -AsSecureString
$env:OPENAI_API_KEY = [System.Net.NetworkCredential]::new('', $researchSecret).Password
Remove-Variable researchSecret
# 已运行的服务需要重启，才会接收本终端的新环境配置。
& .\stop-web.ps1
& .\launch.ps1
```

上述域名和模型名是待替换占位符，未验证任一提供方配置。密钥由该终端的进程环境传入，不放进请求 JSON、聊天、仓库或 MCP 工具参数。真实模型需要到该提供方的网络权限；文章上下文会发给所配置模型。缺少 opt-in 或凭据时任务进入 `needs_configuration`。`evidence_extract` 是明确选择的逐字证据摘录，不会宣称进行了模型分析或独立核验。

已运行的 Node 服务不会自动接收后续终端环境变量。修改生成模型、embedding 或 reranker 的环境配置后，应在设置这些变量的同一终端先运行 `stop-web.ps1`，再运行 `launch.ps1`；启动器会复用健康服务，仅重复启动不能更新旧进程的环境。

embedding/rerank 与生成模型是独立配置。未配置的检索模式应返回配置缺失，不能把关键词结果标成向量或把 demo 称为语义模型。配置由 `research/config.py` 读取，三个值必须成组提供：

- `RESEARCH_EMBEDDING_URL`：OpenAI兼容API根地址，例如 `https://your-provider.example/v1`（程序追加 `/embeddings`）。
- `RESEARCH_EMBEDDING_MODEL`、`RESEARCH_EMBEDDING_KEY`；权重变化时更新 `RESEARCH_EMBEDDING_REVISION`，防止复用旧向量。
- `RESEARCH_RERANK_URL`：完整重排端点；`RESEARCH_RERANK_MODEL`、`RESEARCH_RERANK_KEY`。
- `RESEARCH_INDEX_MODE`：CLI index 的 `keyword/vector/hybrid/rerank` 模式。网页采用每个研究请求选择的模式。

以上服务仅在明确 `RESEARCH_LIVE=1` 时启用，默认无任何远程embedding或重排请求。示例域名不可直接运行。真实服务商接口兼容性仍需验收。完整三Agent权限和限额见 [研究协议](research-multi-agent.md)。

## 更新、重建与恢复

Node 每次研究操作导出当前快照；构建通过原子代次切换，未改片段/向量按实际正文哈希和模型指纹复用。快照带只读事实路径时，Python还会读取SQLite与来源配置：正文变化或来源停用，即使新快照尚未导出，旧证据也会被撤销。模型调用期间出现变化时拒绝切换旧代次或提交过期报告。

```powershell
# 从项目根目录；先通过已鉴权的研究页触发当前快照导出。
$researchPython = Join-Path $PWD '.runtime\research\Scripts\python.exe'
$researchState = Join-Path $PWD 'data\research'
$researchSnapshot = Join-Path $researchState 'live-snapshot.json'
& $researchPython -m research.cli index --state $researchState --snapshot $researchSnapshot
```

同一命令可重复更新；输入及模型指纹完全相同则返回 `unchanged`。更换模型/权重版本会重新生成向量并切换索引。需要完全重建时，将 `--state` 指向一个新的空目录（例如 `data/research-rebuild-20261205`），在核对成功前保留原状态目录与完整任务库；不要为了重建索引删除任务SQLite。

构建失败的 `.building-*` 代次保留供诊断，`CURRENT` 保持原值。修复服务配置、快照或权限后重跑，不手动把失败目录写入 `CURRENT`。清理历史代次前停止研究worker，并只处理已确认不是 `CURRENT` 的代次。任务因进程终止进入 `interrupted` 后从持久请求重试，不把未完成的流或部分报告保存成成功。研究页按3秒轮询实际事件，不承诺供应商 token 流式展示；所选SDK具有流式接口，但本实现有意使用有界非流式调用与持久事件交互。

## CLI、MCP 与评估

可复现的无密钥操作与重试命令见 [research-demo.md](research-demo.md)。CLI 子命令为 `index/create/run/list/get/retry/mcp`；参数使用固定 argv，输出单个 JSON envelope。MCP 使用真实 SDK 的 stdio transport，不启动公开 HTTP 服务，也不会把模型日志写入协议 stdout。

MCP 暴露 `search_articles`、`read_article`、`get_event_history`、`generate_report`。前三者读取本地归档；`generate_report` 创建持久任务并按显式 execution 执行。它不是任意网页下载、文件浏览或 shell 执行工具。只向可信本机客户端配置这个 server；启动命令与快照路径由用户控制。

`research/eval.py` 使用固定语料独立运行四种检索模式，输出 Recall@K、Precision@K、MRR、nDCG、证据覆盖和实测延迟。附带的32题是 AI 编写的合成样本，**独立人工核验数为0**，不能作为真实新闻准确率。生成引文、无依据断言和拒答指标仅在提供实际报告及必要人工标注后计算；没有观测值就保留 null。详见 [fixture 说明](../research/fixtures/README.md) 与 [来源记录](research-provenance.md)。


## 2026-12-08 验收补充

[最新实现、实际归档逐题报告与NOT_RUN状态](research-acceptance-20261208.md)为本轮依据。真实服务缺失，未执行付费模型或下载本地权重。使用`research-acceptance.ps1`统一运行；配置示例`research-config.example.json`复制为被Git忽略的`.env.research.json`后只在本机编辑。加载配置本身不会开启远程调用，需要操作者明确传`-AllowLive`。公开仓库不含完整真实正文。

HTTP本机生成仍使用启动Node进程的环境；验收脚本配置只影响它启动的子进程，不会更新已运行网站。要在网页使用真实服务，在同一个已设置模型环境的终端停止并重新启动网站。可选择显式loopback HTTP服务，需`RESEARCH_ALLOW_LOCAL_HTTP=1`；不允许普通局域网或公网HTTP，密钥和URL不能由文章工具传入。

三角色与原生SDK工具循环保留；模型ID包含`/`时仍通过固定SDK的原生OpenAI兼容调用路径发送原始model ID，协议回归覆盖这一点。单Agent比较路径只供隔离评测，不取代网页默认三Agent流程。

新增`claim_reviews`表为研究SQLite的幂等迁移，记录审核人、依据、判定、时间和报告哈希，事件保留审计。Node管理接口的`action=review`验证当前引用后调用Python持久化；Agent和MCP没有此写权限。人工判断不会自动进入精选，旧编辑／发布审核仍然适用。

最终一致性检查只接收每条主张自己的引用及请求范围；模型必须回传核查片段ID集合。通过表示模型支持性检查通过，不代表独立事实认证。索引与网页校验扩展到来源元数据，历史旧格式报告可能显示失效而要求重新研究。
