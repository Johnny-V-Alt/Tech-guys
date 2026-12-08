# 真实服务验收与实际归档评测 · 2026-12-08

**真实生成、语义 embedding、reranker、单／三 Agent 模型对照：NOT_RUN。** 本机没有这三套服务配置；用户明确选择先完成代码和 NOT_RUN 材料。没有购买模型、下载权重或用模拟结果替代真实成绩。

执行边界：自动审批曾拒绝含 `--run-models` 的命令，理由是可能向未知服务发送文章。未重试或绕过；之后批处理显式禁用 `RESEARCH_LIVE`。本报告不需要读者批准任何已经发生的远程调用，因为没有发生远程模型调用。

## 可核查产物

- [逐题观察](evaluation/archive-20261208/per-question.md)、[完整机器报告](evaluation/archive-20261208/report.json)。
- [开发集](evaluation/archive-20261208/dev/report.json)、[验证集](evaluation/archive-20261208/validation/report.json)。
- [服务配置检查](evaluation/archive-20261208/provider-acceptance.json)、[单／三 Agent 待运行记录](evaluation/archive-20261208/agent-comparison.json)。
- [32题及答案边界](evaluation/archive-20261208/questions.json)、[来源地址与版本](evaluation/archive-20261208/sources.json)、[冻结清单](evaluation/archive-20261208/manifest.json)。
- [工程录屏与讲解](research-job-demo.md)、[求职描述和面试题](research-career.md)。

完整正文只保留在操作者本机 `.cache/archive-benchmark-20261208/snapshot.json`，不随公开仓库上传。公开的短引文、字符范围、正文哈希不能代替完整评测语料。其他机器需要取得相同的合法归档副本并核对冻结哈希；重新抓取网页可能得到不同内容，应建立新版本，不能覆盖冻结清单。

## 数据和标签

从原1105篇归档（791篇全文）选择11篇实际存档，整理32题，8个保守关联事件组，开发和验证各16题。所有同事件问题、同URL feed入口和正文副本保持在同一集合；Cloudflare相关漏洞与搜索产品作为一个更宽的关联簇，避免近邻事件泄漏。这是评测分区，未写回原Node事件表。

**独立人工审核0题，全部标签pending。** 问题、相关性、答案边界和短引文由助手整理，不能称为人类金标；归档中的报道也没有被独立认证。当前片段标签仍需人工补全和裁定，评测输出不能作为事实准确率。

覆盖时间范围、多文章对照、数字、同URL重复feed、无答案及表面指标冲突。归档未找到独立的正反报道对，因此相关题测试“缺对立材料时披露不足”；不声称覆盖了真实双向争议。未向真实归档插入虚构缺正文文章，正向缺正文场景继续由原合成回归覆盖，真实样本待补。

## 实际跑出的关键词基线

K=8，原始发布时间筛选；按dedup_key折叠转载。仅有答案题进入相关性指标分母，无答案题另列。延迟为本机搜索墙钟时间，非端到端模型耗时。

| 分区 | 题数／有答案 | Recall@8 | MRR@8 | nDCG@8 | 延迟中位数ms |
|---|---:|---:|---:|---:|---:|
| dev | 16／11 | 1.0000 | 0.8788 | 0.9079 | 8.70 |
| validation | 16／12 | 0.8750 | 0.6667 | 0.7142 | 9.03 |

这是窄语料、待审核标签下的基线观察。验证集已被用于诊断，不能宣传成从未查看的最终盲测。没有据它调参并宣传提升。

| 指标／路径 | 实际状态 |
|---|---|
| 真向量、混合、重排 | NOT_RUN：无配置，逐题保留null，不填0分 |
| 三个样本×单Agent／三Agent | 6条NOT_RUN；无质量、调用、token、延迟或费用成绩 |
| 模型报告引用有效性、整条主张支持、生成拒答 | null：没有真实模型报告；人工支持评分也没有审核标签 |
| 9道无答案题 | 关键词均返回了候选；这是检索诊断，不能当作生成拒答率 |
| 费用 | null：无真实usage和供应商费率；不会按字符换算成实测token |

失败案例：`archive-25` 的英文Cloudflare材料漏召回（Recall=0）；`archive-26` 的两个CVE材料仅召回一个（Recall=0.5）。中文通用词命中其他中文报道，英文专名没有保证排在前列。保留这些失败结果，不预设多Agent或向量一定更好。

## 可执行入口

```powershell
# 不联网，重现关键词与其余NOT_RUN行
& .\research-acceptance.ps1 -Action Evaluate -Split dev
& .\research-acceptance.ps1 -Action Evaluate -Split validation

# 配置以后再由操作者显式启用真实调用；不要提交这个私有文件
Copy-Item research-config.example.json .env.research.json
# 在本机编辑 .env.research.json，填服务地址、版本和密钥，移除占位符
& .\research-acceptance.ps1 -Action Probe -ConfigPath .env.research.json -AllowLive
& .\research-acceptance.ps1 -Action Evaluate -ConfigPath .env.research.json -AllowLive
& .\research-acceptance.ps1 -Action Compare -ConfigPath .env.research.json -AllowLive
```

`Probe`对每个已配置服务分别发一条有界请求，不以embedding配置决定是否测试reranker。它只检查基础接口，不代替工具调用完整验收。`Compare`默认在同三题、同rerank路径和同上限下分别运行单Agent和三Agent；`--sample-ids`最多6题，可用Python CLI选择。两条路径允许各自选择工具，不能把调用次数差当成严格相同上下文实验。

PraisonAI原生工具循环不替换；单Agent是单独的真实SDK对象，只有既定三只读工具和程序引用检查，不偷偷增加第四个核查模型。三Agent最终核查只看到每条主张自己的精确引文及其版本元数据，不能用未引用材料帮它通过。核查模型必须回传核查过的片段ID集合，程序再核对。语义判断依然有误判可能，人工审核独立保存。

对照运行私有轨迹写到状态目录 `agents/<question-id>/<pipeline>/run.json`，保留真实模型响应版本、逐次usage、耗时、工具参数与实际结果。报告分别列机械引用检查、模型支持检查和人工支持评分。供应商未返回usage、失败请求未返回usage或未配置费率时总费用保持不可用；已观察到的响应仍保留。补检只有实际发生才计数，`full_workflow_observed`不预填为true。

## 新增可靠性约束

- 不足以回答保存为`abstained`，不显示完整成功；格式错误、最终不支持、超时均无完整报告。
- 所有选入证据的文章都必须实际读取正文并查看事件历史。补检继续沿用原请求的日期、主题、来源及工具白名单。
- Node再次核对精确字符范围、正文哈希和版本、来源ID／类型、URL以及发布日期／更新时间／事件时间。来源元数据更正也会使旧报告失效。
- 索引失败不切换CURRENT；SQLite只读实时权威检查可撤销停用、更正正文及来源类型的快照内容。
- 过期worker不能续租、写事件、写检查点或覆盖新尝试结果。成功和拒答是终态，重新研究应建新任务。
- 人工审核必须填姓名、结论和依据，仅经既有管理鉴权／同源写保护；记录绑定报告哈希，不通过Agent或MCP开放审核权限。
- 32题批处理为每次查询更新有界模型适配器，避免把单任务16次embedding预算错误复用于整个评测批次。

依赖仍锁定PraisonAI1.8.8、Qdrant client1.20.0、MCP2.3.0。没有新增运行时依赖。架构、恢复及上游来源见[模块文档](research-agent.md)和[来源记录](research-provenance.md)。


## 自动测试与浏览器记录

本轮实际回归：Python73项通过（18.43s），Node108项／11文件通过（3.12s），TypeScript、pip check与生产构建通过。构建仍有既存JS单包大于500KB提示；没有宣称完成性能优化。静态设计检测0条不等于完整无障碍审计。

[机器检查记录](quality/research-upgrade-checks.json) · [双轴复审及修复](quality/research-upgrade-review.md) · [新SDK协议轨迹（MockTransport）](evaluation/protocol-upgrade-run.json) · [实际工程录屏](demos/README.md)。网页引用定位、人工审核刷新持久化、跨站／缺标记拦截、来源撤销使旧报告失效并阻止审核、390px无横向溢出均实际检查通过。真实模型的正常／冲突／不足录屏仍为NOT_RUN。

本机安装目录已备份并同步，本地`/research`返回200，实际加载`index-C7UH5nRn.js`；原内容库与私有环境文件在重启前哈希保持一致。[更新记录](quality/research-installed-update.json)。后台原有自动采集开启时，启动后数据库可继续正常变化。
