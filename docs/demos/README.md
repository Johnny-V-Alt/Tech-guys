# 本地工程录屏

这三段是实际程序运行录屏，0次模型调用。真实模型三类演示均为NOT_RUN。

| 场景 | 状态与边界 | 录屏 |
|---|---|---|
| 确定性摘录 · 非模型研究 | `succeeded` · `deterministic` | [观看](01-extract.webm) |
| 冲突核查请求 · 真实模型 NOT_RUN | `needs_configuration` · `not_run` | [观看](02-conflict-not-run.webm) |
| 缺证据失败路径 · 非模型拒答实验 | `failed` · `deterministic_failed` | [观看](03-insufficient.webm) |

[实际检查清单](manifest.json) · [证据定位](evidence.png) · [人工审核](manual-review.png) · [移动端](mobile.png)

录屏使用11篇冻结归档的隔离副本，不写用户内容库。工程测试审核人browser-qa-operator仅用于验证持久化，不是人类评测审核，不增加已人工审核题数。
冲突请求在缺配置时终止，没有调用模型判定冲突。缺证据片段是确定性模式失败路径，不是模型拒答质量实验。
复现脚本`scripts/research-browser-acceptance.cjs`需要本机Playwright-core安装路径和新的research-qa测试实例；不包含管理会话或API密钥。
