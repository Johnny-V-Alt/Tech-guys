# 研究模块实施与早期验收记录

最新一轮：[2026-12-08实际归档评测与NOT_RUN验收](research-acceptance-20261208.md)。下文是历史记录，不代表真实模型已验收。

本文保留研究模块首次验收时的真实结果；其中暖白配色、旧资源哈希及该次浏览器测量是历史快照。当前前端已按用户澄清改为深色编辑器工作台，以 [最新视觉验收](cursor-editor-redesign.md) 和 [实际测量记录](cursor-editor-verification.json) 为准。

2026-12-06，分支 `feature/traceable-research-agent`，基线 `206d089`。保留开始时已有工作区改动。首次验收时尚未提交、推送或创建 PR。当前 origin 为 `Johnny-V-Alt/Tech-guys`；请求中的旧仓库名为 `zhichao-tech-news`。

## 已实现

- 现有 React/TypeScript、Node、SQLite、采集、Huey 补抓、去重/事件、人工编辑、writer/checker 和审计继续使用。研究读取同一内容事实，使用独立任务 SQLite 和 Qdrant 检索索引。
- Node 固定 argv 调用 Python；沿用本机管理会话、同源与 `x-tech-action` 写保护。Python 不写原有内容表。研究报告不会自动发布。
- PraisonAI 1.8.8 三角色：取证 Agent 有三种只读工具；核查 Agent 决定接收、补检或拒答；撰写 Agent 仅接收通过核查的材料。最终整条主张再经过核查。权限、输入输出、交接、预算及终止条件见 [协议](research-multi-agent.md)。
- 最多一轮补检，模型共享10次调用、工具12次、任务150秒逻辑上限；Node180秒硬终止。超时、模型或格式异常不保存为完整成功报告。租约与心跳防止过期 worker 重新完成任务。
- 增量索引保留正文哈希、版本、原始日期与字符定位；原子代次切换，复用未变片段向量。实时 SQLite/来源配置检查在快照导出间隔仍能撤销旧内容。报告查看时由 Node 再校验。
- 关键词、向量、混合、重排四模式；真实模型适配器需要显式配置。哈希向量/词项重排只能用于明确标注的演示。
- 真正 MCP stdio server，提供文章搜索、阅读、事件历史和受限报告工具；不是直接导入工具类代替协议集成。
- 首次验收版本使用 awesome-design-md 的 Cursor 参考和 impeccable：暖白/暖灰、墨色文字、橙色操作、细边框、真实阶段状态；保留现有阅读/管理入口。引用区已消除旧浅青色文字残留。

## 实际验证

| 检查 | 本次结果 | 范围与限制 |
| --- | --- | --- |
| Python 回归 | **45 passed，16.37s** | SDK 原生工具循环、补检上限、任务崩溃/租约、索引并发与版本、引文/数字、MCP、评测协议 |
| Node 回归 | **11 files / 106 passed** | 包括新增6项研究接口/引用测试，保留原有内容/编辑/管理测试 |
| TypeScript | 通过 | Node 与 React 两个 tsconfig |
| 生产构建 | 通过 | CSS 对比度修正后重新构建；仍有现有单个 JS chunk 大于500KB提示，不是已完成的性能优化 |
| 独立环境 | `pip check` 通过 | `research-requirements.lock.txt` 固定完整依赖 |
| HTTP 黑盒 | 通过 | 401未登录、403跨源/缺写入标记、400非法策略；配置缺失任务无报告；确定性摘录成功；旧闻排除、刷新持久化、来源停用撤销引用 |
| 浏览器 | 1280px、390px 检查通过 | 无横向溢出；引用点击聚焦 `evidence-0`；刷新恢复同一任务和2条摘录；该次页面未捕获 console error |
| 本机更新 | `/research` HTTP200 | 4320保留原内容库与受保护配置；覆盖文件已备份，记录见 [local update](research-local-update.json) |

可复现命令见 [演示与验收](research-demo.md)。最新可执行脚本、输出文件是依据，不把本表作为将来每次运行都成功的保证。

### 三 Agent 完整执行记录

[research-protocol-run.json](research-protocol-run.json) 由真实 PraisonAI SDK 和本地工具集成测试产生：

`retrieval → verification → retrieval → verification → writing → verification`

本次记录为10次模拟供应商请求、6次实际文章工具调用，包含核查提出的补检问题、两轮真实工具结果、结构化交接、最终报告与主张核查。第二轮只返回新增证据的回归确保前轮通过的证据仍可进入最终核查。另一个测试在再次要求补检时停止且不运行撰写。

**供应商响应被 MockTransport 模拟**，`provider_mode=mock_protocol`、`model_verified=false`。模拟 usage 是协议 fixture，不是实际计费。不能据此声称真实模型准确率或真实模型能稳定选对工具。

HTTP 记录在 [research-http-run.json](research-http-run.json)。脚本只允许明确命名的 `research-qa` 目录、loopback 地址与两个虚构来源 ID，不用于真实内容库；更改来源后会恢复原配置。

### 冻结检索评估

48篇虚构文章、32题、8个事件，按事件分为16题开发集与16题验证集；冻结日期、SHA 和分区在 fixture manifest。独立人工审核数为 **0**。

本次验证集 K=8，每模式16题；有答案的12题用于 Recall/MRR/nDCG 分母，另外4题用于无答案检索诊断。下表来自 [validation JSON](research-eval-validation.json)，四舍五入展示：

| 模式 | Recall@8 | MRR@8 | nDCG@8 | 搜索延迟中位数 ms |
| --- | ---: | ---: | ---: | ---: |
| keyword | 0.9583 | 0.9028 | 0.8931 | 2.38 |
| vector | 0.7917 | 0.9375 | 0.8030 | 14.24 |
| hybrid | 0.8333 | 0.8819 | 0.7579 | 14.83 |
| rerank | 0.9583 | 0.9028 | 0.8629 | 15.20 |

这是 **哈希向量与词项重排的合成工程诊断**，不是语义模型排名结论，也不是新闻研究准确率。无答案题均返回了某些候选，不能凭检索非空决定回答；本次没有生成这些题的模型答案，因此生成拒答、结论支持、引用有效率及计费为 null。没有把模型裁判意见当成人工核验。

## 需要外部配置或人工完成

1. 本机提供生成模型、embedding 和 reranker 的 endpoint/model/凭据，并明确开启 `RESEARCH_LIVE=1`；按演示文档先跑1条真实模型任务，检查真实 usage 与整条主张支持情况。本轮没有付费模型调用。
2. 独立人工核对30–50条真实研究样本与原始材料，冻结金标与事件分区后运行正式评估。当前32条 AI 编写合成题不能冒充“人工核对完成”。
3. 真实中文语义召回、重排收益、跨来源结论质量、真实端到端延迟和调用费用尚未验证。Ragas 未接入，不声称其评分已完成；确定性规则与人工评审入口已提供。

## 工程选择与复用

本机是 Windows + SQLite，无现成 PostgreSQL 服务，因此采用可嵌入持久化的 **Qdrant local**，避免为研究索引新增 PostgreSQL 运维。pgvector 未并存；索引不是内容事实来源，可从 Node 快照重建。部署到多人服务时需另行评估本地 Qdrant 的单进程/文件锁边界。

直接复用安装的 PraisonAI、Qdrant 与 MCP SDK，不复制整套应用。参考来源与许可证在 [provenance](research-provenance.md) 和 THIRD_PARTY_NOTICES。ask-matt 辅助确定模块边界；未发现所列 PraisonAI 官方 skill、mcp-builder、webapp-testing 的本机安装，改用官方文档与已安装 SDK 源码验证接口。impeccable 静态扫描只覆盖能解析的规则，最终以实际浏览器检查补充，不把零条静态告警等同完整无障碍审计。

新增工作包括：归档工具、版本安全索引、角色交接/预算、持久任务桥接、引用验证与界面、MCP 封装、隔离 fixture/评估器及文档；已有采集和编辑能力没有整体迁移。

## 原站点运行补充

实际环境：Python3.12.16、Node24.19.0。该次验收时原站点加载的资源为 `index-DOG6TpKt.js` / `index-CrWQ28eX.css`；浏览器旧 PWA 页面自动应用更新后出现情报研究入口。原有自动采集仍开启，收录数量会继续变化。

在原内容库通过网页创建确定性摘录任务，实际成功，7次文章工具调用、0次模型调用。记录见 [research-live-archive-run.json](research-live-archive-run.json)，浏览器记录见 [research-browser-run.json](research-browser-run.json)。检索还返回两篇其他显示器文章，说明该无模型摘录不能冒充针对特定产品的完整研究答复；它未做语义核查。

PraisonAI会话记忆在本实现明确关闭；跨刷新状态来自独立任务库，检查点用于审计与重试，最终报告单独保存。SDK适配器针对固定1.8.8的实际原生同步/异步客户端边界施加共享预算；升级时应先运行SDK协议集成测试，不能仅改版本号。
