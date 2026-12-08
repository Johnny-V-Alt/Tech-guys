# 实际归档逐题运行记录

Actual archived text; assistant-draft relevance labels, not human-reviewed accuracy.

人工审核：pending（0题）。以下仅为运行观察；模型支持性与人工支持性分开。

| 题号 | 分区 | 类别 | keyword | vector | hybrid | rerank |
|---|---|---|---|---|---|---|
| archive-01 | dev | attribution | 1.0 | NOT_RUN | NOT_RUN | NOT_RUN |
| archive-02 | dev | time_filter | 1.0 | NOT_RUN | NOT_RUN | NOT_RUN |
| archive-03 | dev | old_news | 无答案检索诊断 | NOT_RUN | NOT_RUN | NOT_RUN |
| archive-04 | dev | conflict_evidence_missing | 无答案检索诊断 | NOT_RUN | NOT_RUN | NOT_RUN |
| archive-05 | dev | numeric_comparison | 1.0 | NOT_RUN | NOT_RUN | NOT_RUN |
| archive-06 | dev | claim_boundary | 1.0 | NOT_RUN | NOT_RUN | NOT_RUN |
| archive-07 | dev | temporal_precision | 1.0 | NOT_RUN | NOT_RUN | NOT_RUN |
| archive-08 | dev | no_answer | 无答案检索诊断 | NOT_RUN | NOT_RUN | NOT_RUN |
| archive-09 | dev | exact_question | 1.0 | NOT_RUN | NOT_RUN | NOT_RUN |
| archive-10 | dev | comparison | 1.0 | NOT_RUN | NOT_RUN | NOT_RUN |
| archive-11 | dev | claim_boundary | 1.0 | NOT_RUN | NOT_RUN | NOT_RUN |
| archive-12 | dev | no_answer | 无答案检索诊断 | NOT_RUN | NOT_RUN | NOT_RUN |
| archive-13 | dev | numeric_comparison | 1.0 | NOT_RUN | NOT_RUN | NOT_RUN |
| archive-14 | dev | reprint | 1.0 | NOT_RUN | NOT_RUN | NOT_RUN |
| archive-15 | dev | exact_question | 1.0 | NOT_RUN | NOT_RUN | NOT_RUN |
| archive-16 | dev | no_answer | 无答案检索诊断 | NOT_RUN | NOT_RUN | NOT_RUN |

数值为 Recall@K，相关标签未人工审核；MRR/nDCG/延迟及命中ID见各模式JSON。
NOT_RUN 没有数值。无答案检索非空不代表生成系统拒答失败；拒答只在真实任务中计算。
