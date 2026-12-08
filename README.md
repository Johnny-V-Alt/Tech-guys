# Tech-guys · 可溯源科技情报研究 Agent

在现有科技资讯采集与阅读平台上增加研究层：PraisonAI 检索、证据核查、报告撰写三个 Agent，结合 Qdrant 索引、MCP 工具与逐主张引用，研究结果保留来源、时间和正文版本。

当前分支包含原新闻平台及新增研究层，网页提供阅读、管理与研究入口。

[当前研究源码](https://github.com/Johnny-V-Alt/Tech-guys/tree/feature/traceable-research-agent) · [架构与配置](https://github.com/Johnny-V-Alt/Tech-guys/blob/feature/traceable-research-agent/docs/research-agent.md) · [三 Agent 协议](https://github.com/Johnny-V-Alt/Tech-guys/blob/feature/traceable-research-agent/docs/research-multi-agent.md) · [最新验收](https://github.com/Johnny-V-Alt/Tech-guys/blob/feature/traceable-research-agent/docs/research-acceptance-20261208.md) · [工程录屏](https://github.com/Johnny-V-Alt/Tech-guys/blob/feature/traceable-research-agent/docs/demos/README.md) · [求职讲解](https://github.com/Johnny-V-Alt/Tech-guys/blob/feature/traceable-research-agent/docs/research-career.md)

## 工程能力

- **有界研究流程**：检索 Agent 使用 PraisonAI SDK 原生工具循环；核查可接收、要求一次补检或拒答，撰写仅接收通过核查的证据。
- **可定位引用**：文章ID、正文哈希与版本、精确短引文和字符位置；最终核查绑定每条主张自己的引文，人工审核独立留痕。
- **版本安全检索**：SQLite 作为内容事实源，Qdrant 索引可重建；增量代次切换、来源撤销和元数据变化使旧证据失效。
- **持久任务**：租约、心跳、调用与时间上限，防止过期 worker 覆盖新尝试；重试不承诺恢复未保存的模型响应。
- **实际 MCP stdio**：搜索、正文、事件历史与受限报告工具；模型不具备发布、任意文件或任意网络访问权限。
- **完整产品集成**：React / TypeScript / Node、Python、采集与阅读、引用导航、审核和移动布局。

## 当前验证状态

| 范围 | 已有证据 |
| --- | --- |
| 工程回归 | 最新提交记录Python73项、Node108项通过，TypeScript与构建通过 |
| 三 Agent 协议 | 真实SDK和工具执行，供应商响应由MockTransport模拟；不是模型质量实测 |
| 真实归档试点 | 11篇实际存档、32题、8个关联事件组；开发／验证各16题，独立人工审核0题 |
| 已运行检索 | 关键词基线；验证分区Recall@8为0.875，标签待审核，不是研究回答准确率 |
| 真实模型与语义检索 | 生成、embedding、reranker、单／三Agent对照均为NOT_RUN |
| 录屏 | 确定性摘录、缺配置、缺证据等工程路径，0次模型调用 |

真实归档正文不随仓库发布，完整复现实验需要同版本归档副本；公开合成fixture可用于工程验证。真实模型效果、独立冲突材料、人工审核及未见任务验证仍待完成。项目不宣称三Agent优于单Agent，也不将精确引文存在等同于结论成立。

## 运行研究分支

Windows、Python3.12、Node24，先取得当前分支：

```powershell
git clone --branch feature/traceable-research-agent https://github.com/Johnny-V-Alt/Tech-guys.git tech-guys-agent
cd tech-guys-agent
& .\setup.ps1
& .\research-setup.ps1
& .\launch.ps1
```

打开 http://127.0.0.1:4320/research 。无模型配置时可显式使用确定性摘录；真实模型研究需要私有服务配置与明确开启，操作见[验收入口](https://github.com/Johnny-V-Alt/Tech-guys/blob/feature/traceable-research-agent/docs/research-acceptance-20261208.md)。

## 上游与新增工作

NewsNow、TrendRadar 等提供平台与采集基础，daily.dev／Folo提供部分前端参考；本项目新增研究工具、索引代次、Agent交接、任务持久化、引用校验、审核与评测。来源及许可证见[复用说明](https://github.com/Johnny-V-Alt/Tech-guys/blob/feature/traceable-research-agent/docs/research-provenance.md)与本仓库第三方声明。

---

## 原新闻平台：安装与使用

以下保留采集、阅读、编辑及运维说明；在默认main运行这些命令不会自动获得尚在功能分支的研究模块。

## 下载后怎样运行

准备以下环境：

- Windows 10/11、PowerShell。推荐 PowerShell 7。
- Node.js **24**、Corepack（包管理器版本由 `web/package.json` 固定）。开发验证版本为 Node.js 24.19.0。
- Python **3.12**，开发验证版本为3.12.16。
- 首次安装需要联网下载依赖。源码仓库不包含依赖二进制、已采集文章、密钥或模型。

在项目根目录打开 PowerShell：

```powershell
# 首次安装
& .\setup.ps1

# 启动网站
& .\launch.ps1
```

如果系统策略阻止运行该脚本，可仅为这次进程执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1
```

安装完成后，也可以双击：

| 文件 | 用途 |
| --- | --- |
| `启动网站.cmd` | 启动网站并打开浏览器 |
| `打开管理.cmd` | 打开本机管理页面 |
| `停止网站.cmd` | 停止启动器记录的本项目服务 |

首页：`http://127.0.0.1:4320/`。启动器会在就绪后返回，关闭启动窗口不会停止后台服务；需要停止时双击 `停止网站.cmd`。电脑重启后需要重新运行 `启动网站.cmd`。首次内容库为空，服务启动后会自动采集，状态可在来源页和管理页查看。迁移电脑后需要重新安装依赖，不能只搬运构建产物。

`setup.ps1` 会在项目内创建 `.runtime`、`.cache`、`data`、`logs`。不依赖原开发电脑上的D盘路径。需要指定Python位置时：

```powershell
& .\setup.ps1 -PythonExecutable 'C:\你的Python312\python.exe'
```

## 已接通的功能

- 多来源采集、RSS与正文提取、统一SQLite内容库、失败状态和原始字段保存。
- 清洗、去重、领域/类型分类、同事件关联、版本与后续进展记录。
- 桌面和手机阅读、关键词搜索、来源/领域/时间/类型筛选、分页和本机收藏。
- 文章正文/来源摘要、原始日期、引用链接与分类依据。
- 人工推荐、推荐理由、短引文、核验说明与撤下。
- 可选AI归纳、评分、精选、简报归档；无模型时明确为空，不生成假摘要。
- 本机管理、同源写入保护、分类/关系纠错、来源配置、任务日志和审计。
- 服务运行期间定时采集、失败重试、一键启动/停止、诊断与数据库备份。

首页默认近72小时、已有计算机科技依据的资讯。待确认和全部原始收录可切换查看。规则可能误判，保留人工纠错；不宣称完整覆盖互联网。来源摘要不等于本站独立事实核验。

## AI 是可选项

没有模型接口，也能采集、浏览、搜索、收藏和人工选稿。

实际AI分析需要自行配置模型服务、密钥和预算。默认关闭：

```powershell
$env:AI_MODEL = 'provider/model'
$env:AI_API_BASE = '服务商要求的地址'
$env:EDITORIAL_AI_ENABLED = '1'
$secret = Read-Host 'API key（仅在本机输入）' -AsSecureString
$env:AI_API_KEY = [System.Net.NetworkCredential]::new('', $secret).Password
Remove-Variable secret
& .\editorialize.ps1
```

占位符需要替换；使用默认地址的服务可不设置 `AI_API_BASE`。模型适配沿用TrendRadar/LiteLLM。默认每轮新增分析最多2条、应用层调用最多4次；限额不是费用保证。实际模型兼容性、质量和计费尚未完成真实验证。

模型提供带引文的事实、变化、意义和评分理由；程序检查原文引文、数值、单位和日期，另一次模型调用检查来源一致性。评分权重：相关性25、时效30、依据20、影响15、新增信息10。时效门槛由程序控制，旧闻不能靠高分变成新消息。模型检查不是独立事实核验。

不要提交API密钥、管理码或真实数据库。管理只监听本机，不是面向公网的多用户账户系统。部署公网需要另行完成服务与权限配置；GitHub源码仓库本身不会运行网站。

## 代码复用

| 项目 | 直接使用的部分 | 来源 |
| --- | --- | --- |
| NewsNow | 网站工程、React/TanStack Router/Query、来源适配、缓存、科技热榜卡片、PWA、db0/better-sqlite3 | [newsnext/newsnow](https://github.com/newsnext/newsnow) |
| TrendRadar | 热榜采集、RSS解析、ArticleReaderTools、关键词匹配、AIClient、AI批处理/JSON提取与提示词加载 | [sansan0/TrendRadar](https://github.com/sansan0/TrendRadar) |
| Trafilatura | 网页正文提取备用实现 | [adbar/trafilatura](https://github.com/adbar/trafilatura) |
| RapidFuzz | 相似标题候选检索 | [rapidfuzz/RapidFuzz](https://github.com/rapidfuzz/RapidFuzz) |

`zenfeed`仅作结构参考，没有复制其代码；Folo 的文章行组件与 daily.dev 的卡片组件直接复用，来源与许可证见下文及 `THIRD_PARTY_NOTICES.md`。新增的主要是模块衔接、存储协议、跨来源处理规则、评分门槛、阅读页面组合和本机管理。上游固定提交、文件指纹与说明见 `UPSTREAM.json`。

保留所有第三方许可证和来源声明。TrendRadar及采集端为GPLv3，NewsNow原代码保留MIT声明；详见 `LICENSE`、`web/LICENSE`、`collector/LICENSE`、`vendor/TrendRadar/LICENSE` 和 `THIRD_PARTY_NOTICES.md`。后端整合代码按GPLv3提供，改版后的 portal 前端采用AGPL-3.0-only；第三方代码继续适用各自许可证。

## 结构

```text
web/                   NewsNow基础上的网站、API和SQLite存储
collector/             采集/整理/可选AI编辑连接程序与测试
vendor/TrendRadar/     固定版本的上游源码与许可证
config/                来源、整理规则、编辑策略和提示词
scripts/               本机环境、固定任务入口与数据库维护
setup.ps1              首次依赖安装、初始化与构建
launch.ps1             本机启动器
PROCESSING.md          整理协议及人工修正规则
EDITORIAL.md           编辑、评分及模型配置细节
```

## 验证

原集成版通过133项自动测试（Node86、Python47）、62项隔离管理接口检查和桌面/手机浏览器验证；完成8个来源的真实采集。模型测试使用模拟接口，不能据此推断真实模型效果。公开仓库不携带开发机器的文章库、管理会话或测试数据。

安装完成后的检查命令：

```powershell
. .\scripts\env.ps1
& $collectorPython -m pytest collector -q
Push-Location web
try {
  corepack pnpm exec vitest run
  corepack pnpm run typecheck
} finally { Pop-Location }
& .\doctor.ps1
```

修改代码后先停止网站，再在 `web` 目录执行 `corepack pnpm run build`，避免Windows锁住SQLite原生模块。默认服务内调度已经负责定时采集；如果使用 `run.ps1 -Watch`，先在管理页关闭服务内自动采集。

前端改版复用 daily.dev 卡片组件与 Folo 文章行组件，保留固定版本源码和许可证。改版后的 portal 前端采用 AGPL-3.0-only；后端及原有组件的许可证见 THIRD_PARTY_NOTICES.md 和 LICENSE-AGPL-3.0。

## 正文补抓

直接复用 Huey 3.5.4 的 SQLite 持久队列和原生重试机制，继续使用 Trafilatura 提取网页正文。补抓会扫描内容库中的历史缺正文记录，不依赖文章仍在当前 RSS 或热榜中。成功结果经原有 outbox 校验入库，并保留标题、原始发布日期和来源采集状态。

- 服务运行且自动采集开启时，每约 120 秒执行一轮补抓；默认每轮最多 12 篇（上限 20），同站点请求间隔至少 2 秒。采集与补抓任务串行运行。关闭自动采集也会关闭自动补抓。
- 普通失败总共最多尝试 4 次，原生重试延迟为 300/600/1200 秒；实际执行时间还取决于下次调度和排队情况。401/403/404/410/419 或访问验证页记录为受限，不自动反复请求。
- 管理页面的“正文补抓与重试”可以手动重试失败记录；也可运行 `.\backfill.ps1 -Budget 12 -RetryFailed`。来源设置支持单独启停正文补抓。
- `config/body-backfill.json` 管理频率与重试策略，`config/sources.json` 中的 `max_body_reads` 控制每轮数量。
- 队列与状态保存在 `data/body-backfill/`，不提交到 Git。迁移运行数据时保留整个 `data` 目录。文章页显示排队、重试、受限及错误原因，已成功补齐后自动更新。
- 受来源权限、网络和页面结构限制，不能保证所有网页都能取得正文。只有标题时保留原始链接，不把访问验证页或凭空生成的摘要当作原文；本流程无需 AI 密钥，也不会调用模型。

## 新闻配图与阅读排版

正文补抓现在直接复用 Trafilatura 的 HTML、图片、格式和链接提取，前端使用 DOMPurify 清洗外部 HTML，并导入 github-markdown-css 的现成正文样式。保留阅读器与字号调整功能，配色跟随下文的桌面界面改版；纯文本仍用于搜索、分类和无图文版本时的阅读。

- 图文单独存入 `content_article_documents`，与正文指纹关联。普通纯文本采集不会覆盖已有图文；实际内容变化后，旧图文会失效并重新补全。图片和格式升级本身不冒充新闻的新进展，也不改写原始发布日期。
- 已有纯文本全文也会重新进入 Huey 队列；按原始发布时间优先补全最新新闻，已有队列会同步更新优先级，未知日期不冒充新资讯。管理员可用“图文补全与重试”重试失败记录和存在缺图的文章。
- 已验证的公开 HTTPS 图片缓存在 `data/article-images/`，按图片内容哈希去重；前端只加载本机缓存地址。图片 API 只读取缓存，不代理任意 URL。支持 JPEG、PNG、GIF、WebP、AVIF，不缓存 SVG、HTML 或非公开地址响应。
- 每篇最多缓存 24 张、单图最多 4 MB、每篇新下载约 12 MB；每张图开始前检查本篇已耗时，超过 30 秒不再发起下一张请求。一次在途请求仍受连接/读取超时控制。这些限制避免大图文章长时间占满补抓任务。
- 取图失败时保留可见提示与原文入口，不制造配图。已有历史文章会逐批补全，并非更新代码后瞬间全部完成。
- 整个流程无需模型密钥；图片属于原始来源，运行缓存不提交 Git。搬迁实例时应保留整个 `data` 目录。


### 桌面界面（2026-12-04）

采用系统字体、中性色和蓝色交互强调，页面统一跟随系统明暗外观；精简首页入口与筛选，突出真实入库时间和采集状态。阅读页的 AI 说明改为可展开的一行，原文、摘要与仅标题入口仍明确区分。配色、验证记录和边界见 [桌面界面改版](docs/apple-desktop-design.md)。


## 可溯源科技情报研究（2026-12-05）

新增 `/research`：PraisonAI 资料检索、证据核查、报告撰写三个 Agent，带有限补检、片段引文和持久历史。文章内容仍由已有 Node/SQLite 入库协议管理；Qdrant 是可重建的独立检索索引。关键词搜索与既有 writer/checker 编辑、人工推荐和审计继续保留。

先运行 `research-setup.ps1` 安装锁定的独立 Python 环境，再启动网站；本机管理会话解锁研究页。默认不调用真实模型。无密钥时可明确选择“确定性证据摘录”，不会将其冒充多 Agent 模型分析。真实模式需要管理员在本机配置服务与 `RESEARCH_LIVE=1`。

2026-12-06 根据用户澄清，前端改为 Cursor 编辑器系深色工作台：紧凑导航、内容标签、分栏阅读与真实任务状态，替代此前误用的官网暖白配色；参考与适配见 [DESIGN.md](DESIGN.md)。没有使用专有字体和品牌标识。

- [架构、配置、索引更新与恢复](docs/research-agent.md)
- [三 Agent 交接、上限与实际协议运行记录](docs/research-multi-agent.md)
- [演示命令与3–5分钟讲解脚本](docs/research-demo.md)
- [验收记录及待配置事项](docs/research-verification.md)
- [复用来源与许可证](docs/research-provenance.md)

附带32题为明确标注的合成工程评测，独立人工审核数为0；真实模型/embedding/重排质量和30–50题人工核验仍待外部配置与人工验收，不能据模拟协议或合成分数声称真实效果。
