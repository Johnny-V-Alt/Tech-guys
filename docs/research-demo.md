# 可复现研究演示与验证

以下命令从项目根目录运行，使用独立环境和固定合成快照，不需要密钥，不访问示例来源 URL。产品名与数值均为虚构。命令说明预期行为；实际执行日志与评估 JSON 才是验证结果。这里不预填任何准确率或耗时。

```powershell
& .\research-setup.ps1
$researchPython = Join-Path $PWD '.runtime\research\Scripts\python.exe'
$researchState = Join-Path $PWD 'data\research-demo'
$researchSnapshot = Join-Path $PWD 'research\fixtures\snapshot.json'
New-Item -ItemType Directory -Force -Path $researchState | Out-Null

& $researchPython -m research.cli index --state $researchState --snapshot $researchSnapshot
```

建立逐字摘录任务：

```powershell
$researchRequest = Join-Path $researchState 'demo-request.json'
@{
  question = 'When did EmberBoard 5 launch, and what did the independent laboratory measure?'
  execution = 'evidence_extract'
  mode = 'keyword'
  start = '2026-12-01'
  end = '2026-12-01'
} | ConvertTo-Json | Set-Content -LiteralPath $researchRequest -Encoding utf8
$created = (& $researchPython -m research.cli create --state $researchState --snapshot $researchSnapshot --request $researchRequest) | ConvertFrom-Json
if (-not $created.ok) { throw 'Demo task creation failed; inspect the JSON error code.' }
$researchTaskId = $created.data.id
& $researchPython -m research.cli run --state $researchState --snapshot $researchSnapshot --id $researchTaskId
& $researchPython -m research.cli get --state $researchState --id $researchTaskId
& $researchPython -m research.cli list --state $researchState
```

应看到真实本地检索产生的片段、工具事件、状态与报告；摘录报告应标记 `execution=evidence_extract`、`model_verified=false`，没有模型一致性核验。找到相关原文不保证这些摘录完整回答了复合问题。

重试只适用于失败、中断或配置缺失的任务。先检查 `failure_reason` 与最后检查点，修正原因后执行：

```powershell
& $researchPython -m research.cli retry --state $researchState --id $researchTaskId
& $researchPython -m research.cli run --state $researchState --snapshot $researchSnapshot --id $researchTaskId
```

已成功任务不应重复产生报告。worker 意外退出后，租约过期会转为 `interrupted`；重试从持久请求重新执行，不承诺复用未完成的外部模型响应。

MCP stdio 启动命令：

```powershell
& $researchPython -m research.cli mcp --state $researchState --snapshot $researchSnapshot
```

这条命令等待 MCP 客户端输入，空终端不会显示交互聊天。客户端需以本项目根目录为工作目录，或先将项目根目录加入其 `PYTHONPATH`，配置同一解释器与 argv。示意配置中的路径须替换为自己的绝对路径；此示例不代表已把 server 注册到任何客户端：

```json
{
  "command": "C:\\path\\to\\project\\.runtime\\research\\Scripts\\python.exe",
  "args": ["-m", "research.cli", "mcp", "--state", "C:\\path\\to\\project\\data\\research", "--snapshot", "C:\\path\\to\\project\\data\\research\\live-snapshot.json"],
  "env": {"PYTHONPATH": "C:\\path\\to\\project", "PYTHONUTF8": "1"}
}
```

可通过客户端 `tools/list` 检查四个工具，再以 `keyword` 调用 `search_articles`。`generate_report` 默认真实模型执行；无密钥演示必须显式传 `execution=evidence_extract` 和 `mode=keyword`。

运行测试与固定检索对比：

```powershell
& $researchPython -m pytest research -q
& $researchPython -m research.eval --demo --split dev --output data\research-eval\synthetic-dev.json
& $researchPython -m research.eval --demo --split validation --output data\research-eval\synthetic-validation.json
```

每个分区16题，每题分别运行 keyword/vector/hybrid/rerank。`--demo` 明确使用非语义哈希向量和词项 reranker；这里只验证真实索引与评估流程，不证明真实语义模型或 PraisonAI 的效果。只调 dev，确定配置后再看 validation；不要按 validation 结果继续调参并仍称它为未见验证。

报告包含冻结 SHA、分区、K、逐题命中、聚合分母、实测 build/search 延迟和 `human_review_status`。token 和费用为 null。没有实际回答文件时，引文有效率、无依据断言率与生成拒答正确率也为 null。完整32题可以用 `--split all` 跑工程诊断，但该分数混合开发与验证，不能用作最终留出集成绩。

网站验证时，先运行网站并进入管理员会话，再打开 `/research`。使用已有文章的日期与来源范围创建任务，观察工具调用、状态、结论、限制与原文入口；停用来源或修改正文后重新查看旧报告，检查证据已过期提示。真实站点数据、管理员会话和模型响应不随本合成 fixture 提供。


## 4分钟求职演示脚本

- **0:00–0:40**：打开 `/research`，说明“现有采集/补抓/去重不变；SQLite是事实来源，Qdrant是可重建索引”。演示资料明确标为虚构；不要把它当作最新新闻。
- **0:40–1:30**：打开 `docs/research-protocol-run.json`，按实际events展示检索→核查→补检→核查→撰写→整条主张核查。解释这是实际SDK与本地工具、模拟供应商协议；三角色共享预算，只有检索角色有三种读工具。
- **1:30–2:20**：在网页用确定性摘录方式选择时间/来源，展示引文锚点、来源材料、正文版本及人工复核入口。明确这一步无模型，不能冒称多Agent推理。
- **2:20–3:00**：刷新页面，显示同一持久任务；展示无凭据任务为 `needs_configuration`。讲解崩溃租约、失败重试与报告不自动精选。
- **3:00–3:35**：运行真实 MCP stdio 协议测试，展示 discovery/list/search/read/history 与非法参数返回。说明没有开放公网下载或shell工具。
- **3:35–4:00**：打开检索对照JSON与验收清单，说明32题是未独立人工审核的合成样本，真实模型质量、费用与人工金标仍待验收。说明下一步如何做真实小批量评估，不宣称线上准确率。

```powershell
$env:RESEARCH_RECORD_PATH = Join-Path $PWD 'docs\research-protocol-run.json'
& $researchPython -m pytest research\test_sdk_protocol.py -q
```

真实模型小批量验收：在本机按配置文档启用生成模型（关键词模式先不配置向量服务），把请求 JSON 的 `execution` 改成 `praisonai`、`mode` 设为 `keyword`，只创建和运行1条任务。逐项核对工具事件、补检是否必要、整条主张是否被材料支持、原始发布日期与实际usage；成功后再扩大到开发集。不要直接把整套验证集作为提示词调参数据。向量/重排验收先跑1条相同问题，再明确选择真实provider执行 `research.eval --modes keyword vector hybrid rerank`；不加 `--demo`，服务必须已经配置且 `RESEARCH_LIVE=1`。

## 隔离 HTTP 验收

先用 `web/scripts/research-fixture.ts` 在名称含 `research-qa` 的新目录建立虚构资料，用该目录的 `PORTAL_APP_ROOT`、`CONTENT_DB_PATH` 在4322启动站点，`RESEARCH_LIVE=0`。脚本会读取该隔离目录自己的管理码，不输出它；只接受两个虚构来源ID。

```powershell
& $researchPython -m research.verify_http --root D:\path\research-qa-demo --url http://127.0.0.1:4322 --output data\research-eval\http-run.json
```

该脚本创建两条任务并测试来源停用；它会恢复来源配置。不要把实际内容库重命名成 research-qa 来绕过检查。`docs/research-http-run.json` 保存的是本轮隔离运行结果。
