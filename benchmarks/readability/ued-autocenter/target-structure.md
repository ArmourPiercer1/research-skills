# 目标结构 — ued-autocenter（升级后应产出的形态）

升级后的 review-writer（plan-first）+ readability-auditor 从 `input-dossier.json` 重新生成时，应产出符合下列结构的报告；对照 `current-report.md` 的失效模式（R1–R12）逐条纠正。评价指标见升级文档 §14.2（**不设"越短越好"**，关键是层级与认知负担下降）。

## sota_evidence_class = fragmented_evidence

`input-dossier.json` 的 `header.sota_evidence_class = fragmented_evidence`（跨任务/跨模态、无统一 benchmark），故 review-writer 走 `state-of-the-art.md` 的 **fragmented-evidence** 分支，重心 = 能力前沿 / 证据可比性 / 迁移边界，标题改为"技术景观与迁移评估"，不用统一 benchmark 排名文体。

## 目标目录（升级文档 §7.2）

```
0. 决策摘要（Layer 1，约一页）        ← 纠 R1：一句话结论 + 3–5 关键发现 + 最大缺口 + 下一步，不是压缩版正文
1. 问题定义与证据边界                  ← 纠 R8：直接证据 vs 迁移证据显式分层
2. 方法比较矩阵（Layer 2）             ← 纠 R4/R10：从 comparison.cells 出真表，第二轴线只在表里
3. 能力前沿与迁移边界（按子型）         ← 纠 R7：每条工程判断写出 warrant（证据→本项目结论的桥）
4. 分层证据综合（Layer 3，单一轴线）    ← 纠 R2/R3/R11：每段单一修辞角色，takeaway→evidence→boundary→implication
5. 分阶段实施与验证
6. 未决问题
7. 检索方法与覆盖局限                  ← 纠 R9：正文只给计数，完整未获取 ID 清单进附录 A
附录 A：未获取全文清单
附录 B：详细证据矩阵（claim_id/locator，机器视图）
```

## 逐条纠正判据

| 错误 | 目标 |
| --- | --- |
| R1 abstract-overload | 决策摘要 = 一句话结论 + 3–5 takeaway + 最大不确定 + 下一步；不塞全部结论 |
| R2/R3 paragraph-overload | 每段一个 primary role；>600 字必拆；闭环优化拆成 主选择/工程增强/替代方法/迁移边界 |
| R4 repeated-axis | 只保留一条主组织轴线；第二轴线用比较矩阵，不再写一遍横向对比散文 |
| R5 citation-wall | 每段引用簇 ≤4；同源相邻合并；>4 篇共同支持只留代表性来源 |
| R6 parenthetical-overload | 每段括号 ≤3；限定提为独立句 |
| R7 warrant-implicit | 工程迁移判断显式写 evidence→target_condition→warrant→boundary |
| R8 direct-vs-transfer | 直接证据与迁移证据视觉分层（矩阵"直接性"列 + 正文标签） |
| R9 unacquired-in-main-text | 正文只写"纳入 75、全文 24、未获取 51、哪些主题证据偏薄"，ID 清单进附录 A |
| R10 missing table | 据 comparison.cells 出 行=方案×列=判据 的表 |
| R11 repeated-conclusion | GP-BO 选型结论只在决策摘要 + 一处证据综合出现，不反复重证 |
| R12 acronym-density | 首次出现给"全称（缩写）：本项目角色"；加术语—模态—角色表 |

## 自动指标目标（§14.2，before → after）

- `paragraphs_over_600`：多 → **0**
- `sentences_over_150`：多 → 明显下降
- 每节 reader_question / takeaway：无 → **100%**（plan.py check 强制）
- comparison table 满足：无 → **有**（missing-comparison-table 清零）
- claim / 引用 / 强度保留：修订前后 **100%**（readability 审计保护层）
- high readability violations：多 → **0**（readability gate pass）
