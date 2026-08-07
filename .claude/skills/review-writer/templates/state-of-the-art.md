---
type: state_of_the_art
title: "<主题> — 技术景观与路线报告"
purpose: "<为什么写、支持什么决策> (dossier.header.purpose)"
audience: "<受众> (dossier.header.audience)"
date: "<YYYY-MM-DD>"
claim_scope: "允许: <...> / 不允许: <...> (dossier.header.claim_scope)"
sota_evidence_class: "<benchmark | fragmented_evidence | decision_landscape> (dossier.header.sota_evidence_class)"
---

> **写作指引（完稿后连同本行删除）**：先过 `plan.py check`（text-plan 已定每节 reader_question/takeaway、每段单一角色），再据 `review-dossier.json` + `text-plan.json` 成稿。引用 `[@pool_id]` 取自各 claim 的 `citations`；每个承证句尾附 `<!-- @claim <id> @strength <s> -->`；不新增事实/引用、不改 strength、不删限定。**强比较词（最佳/显著优于/SOTA）须挂 ≥moderate 且有 direct 证据的 claim**，否则审计拦停。
>
> **按 `header.sota_evidence_class` 选主结构**（升级文档 §13）——writer 依证据可比性自动选，不因用户写了"SOTA"就强用排名文体：
> - `benchmark`：同任务/同数据/同指标、可直接排名 → 重心 = leaderboard / 方法 / 公平性 / 失败模式。
> - `fragmented_evidence`：跨任务/跨模态、无统一 benchmark → 重心 = 能力前沿 / 证据可比性 / 迁移边界。**默认按此**（跨域证据最常见）。
> - `decision_landscape`：为项目选型、证据来自相邻领域、需工程推断 → 重心 = 决策判据 / 证据地图 / 推荐架构 / 验证计划。
>
> **体裁诚实**：若直接面向本任务的证据很少、多为迁移证据，标题与正文用"技术景观与迁移评估/路线决策报告"，不用"统一 benchmark SOTA"叙事——避免每节都要补边界声明。
>
> **selection_v1（当 `dossier.writing_pipeline.narrative_planning == selection_v1`）**：**章节以 `text-plan` 为准，不用本模板的固定编号**——本模板只固定保留报告头、决策摘要、覆盖局限与附录框架；正文各节的标题与顺序读 `text-plan.sections`（`section_id` 只是逻辑 id，**最终 Markdown 标题层级由 `text-plan.heading_level` 给出且只能逐级增加**，禁止 `## 2 → ## 3.1` 缺层）。比较表主表**只放** `narrative-plan.comparison_strategy.main_table_criteria`，完整判据（`appendix_criteria`）进附录 B；`audit_only`/`omit_with_reason` claim 绝不落任何区域。

# <主题> — 技术景观、证据边界与路线建议

**报告类型**：SOTA / 技术景观报告（`sota_evidence_class=<…>`）· **目的**：<…> · **受众**：<…> · **结论适用范围**：<在哪些设定下的"最先进"；哪些只是跨域迁移>

## 0. 决策摘要（Layer 1 · 约一页）

> **摘要后置（Fast Track）**：正文与编辑完成后，**依据最终正文重写本摘要**——压缩正文而非机械拼接字段；每条结论须可定位至正文某处（`regenerate_summary_after_edit: true` 时尤其如此）。结构固定五件，让 2 分钟读者拿到结论：
- **一句话结论**：《正文主张的一句话浓缩，挂 claim 标记》
- **推荐架构 / 领先方法**：《正文相应节的浓缩》
- **3–5 条关键发现**：《正文中论证最充分的 3–5 条，每条一行、带强度》
- **最大证据缺口**：《正文"证据边界"节的核心缺口》
- **下一步验证**：《首批要在本装置/本设定验证的迁移风险》
- **不可过度解读**：《正文"未决问题"的核心限定——例如"目前无直接 <任务> 统一 benchmark"》

## 1. 问题定义与证据边界

- **任务定义**：《要比较的到底是什么任务/能力》
- **直接证据 vs 迁移证据**：《显式分层——哪些证据直接面向本任务（direct），哪些来自相邻模态/任务只作迁移支持（transfer）。这条分层贯穿全文，不混为一谈。》
- **评价口径**：《在什么指标、什么设定下比较；`benchmark` 型给统一口径，`fragmented` 型说明为何无统一口径》

## 2. 方法比较矩阵（Layer 2）

> 据 `dossier.comparison.cells` 成表：行=方案/方法族、列=判据、每格 = `value` + 绑定 `claim_id`（人类版不显示 claim_id，但每格须有据）。**只填 cells 里有的**——`cells` 不存在就不出空表（改用叙述）。第二组织轴线只在这张表承担，正文不再写一遍长篇横向对比散文。
>
> **列数上限 6（Fast Track）**：固定 3 列（`直接性 / 主要边界 / 本项目角色`）+ 判据列；判据 >3（总列 >6）时**拆表**——主文留与读者决策最相关的 3 个判据做简表，完整 `cells`（含 value+claim_id 绑定）进附录 B 详细证据矩阵。**selection_v1 下主表判据严格取 `narrative-plan.comparison_strategy.main_table_criteria`、附录 B 用 `appendix_criteria`**（拆分是 plan 合同，不再由模板临时决定；主表超列 `readability.py --narrative-plan` 判 `plan-not-realized` high）。

| 方法族 | 《判据1》 | 《判据2》 | … | 直接性 | 主要边界 | 本项目角色 |
| --- | --- | --- | --- | --- | --- | --- |
| 《方案A》 | 《value [@id]》 | … | | 《direct/迁移》 | | |

## 3. 主结构（按 sota_evidence_class）

- **benchmark** → **Leaderboard 与方法**：《相同口径下的排名与领先方法 [@id]；给出公平性说明（同数据？同算力？）与失败模式》
- **fragmented_evidence** → **能力前沿与迁移边界**：《各能力维度当前最好能到哪；哪些结论只在源任务成立、迁到本任务的条件与风险》
- **decision_landscape** → **推荐系统架构**：《逐子系统给推荐组件 + 强度；每条工程推断写出 `dossier.warrants` 的 warrant（证据→本项目结论的桥），不自造迁移理由》

## 4. 分层证据综合（Layer 3 · 单一组织轴线）

> 按 `text-plan.organizing_axis` 一条轴线逐主题综合，每节遵循 takeaway → evidence → boundary → implication 四步；反证必写；保留适用范围（不把"某设定下成立"综合成"普遍成立"）。工程迁移段以稳定标签起头（"本节性质：工程迁移判断"），仅在强度变化处标记，不逐句重复"工程推断"。

## 5. 分阶段实施与验证（decision_landscape 必写；其余可选）

《MVP → 学习式增强 → 闭环上线条件 → 关键消融与验收指标。推荐强度如实（多为 moderate/工程判断）。》

## 6. 未决问题

《跨域迁移中尚未回答的关键问题；哪些必须在本装置/本设定实测》

## 7. 检索方法与覆盖局限

《纳入 N 篇、获取全文 M 篇、未获取全文 K 篇；**哪些主题因而证据偏薄、这可能如何改变结论**；独立性未验证 caveat（`coverage_limitations.independence_caveat`）。完整未获取 ID 清单见附录 A，正文只给计数。缺本节审计 `missing-coverage-limitations` 拦停。》

---

## 附录 A：未获取全文清单

《`coverage_limitations.unacquired_ids` / `abstract_only_ids` 的完整机器清单放这里，不进正文（升级文档 §1 原因九）。》

## 附录 B：详细证据矩阵（可选）

《每格 claim_id、locator、strength 的完整版——机器审计视图，人类主文不展示。》
