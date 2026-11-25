---
type: decision_review
title: "<决策问题一句话>"
purpose: "<为什么写、支持什么决策> (dossier.header.purpose)"
audience: "<受众> (dossier.header.audience)"
date: "<YYYY-MM-DD>"
claim_scope: "允许: <...> / 不允许: <...> (dossier.header.claim_scope)"
---

> **写作指引（完稿后连同本行删除）**：只从 `review-dossier.json` 写；引用 `[@pool_id]` 取自各 claim 的 `citations`；每个承证句尾附 `<!-- @claim <id> @strength <s> -->`；不新增事实/引用、不改 strength、不删限定。强比较词须挂 ≥moderate 且有 direct 证据的 claim。
>
> **selection_v1（当 `dossier.writing_pipeline.narrative_planning == selection_v1`）**：**章节以 `text-plan` 为准**——本模板只固定保留报告头、执行摘要、覆盖局限与附录框架；正文各节标题/顺序读 `text-plan.sections`，**Markdown 标题层级由 `text-plan.heading_level` 给出且只逐级增加**（禁跳级）。第四节比较表主表**只放** `narrative-plan.comparison_strategy.main_table_criteria`，完整判据（`appendix_criteria`）进附录详细矩阵；`audit_only`/`omit_with_reason` claim 绝不落任何区域，`appendix` claim 不在正文重证。

# <决策问题> — 技术决策评审

**报告类型**：决策评审（decision review）· **目的**：<…> · **受众**：<…> · **结论适用范围**：<允许 X；不做 Y 类断言>

## 一、执行摘要
《3–6 句：决策问题、候选方案、推荐及其**强度**（strong/moderate/tentative）、最大不确定性。推荐句挂 claim 标记。》

## 二、决策问题与适用范围
- **决策**：《`dossier.comparison.decision`》
- **候选方案**：《`alternatives` 各项》
- **判据**：《`criteria` 各轴》
- **适用范围与免责**：《本报告结论只在什么条件下成立；明确**不**声称"完整覆盖领域"，除非检索协议达标。》

## 三、证据获取与覆盖情况
《纳入 N 篇、获取全文 M 篇；概念矩阵覆盖情况；检索/滚雪球范围。**独立性 caveat**（来自 `coverage_limitations.independence_caveat`）在此点明。》

## 四、候选方案比较
《据 `dossier.comparison.cells` 成表：行=方案、列=判据，每格 = `value` + 绑定 `claim_id`（人类版只显示 `value` + `[@id]`，不显示 claim_id）。只填 cells 里有的，不自造格；`cells` 为空则退化为叙述比较，不硬造空表。》

| 方案 | 《判据1》 | 《判据2》 | … |
| --- | --- | --- | --- |
| 《ManifoldDFO》 | 《value [@id]》 | … | |

## 五、关键证据综合
《**逐判据横读**，综合支持/反对/限定证据。每条论断挂强度与标记；反证必写；保留适用范围（不把局部量写成整体量）。》

## 六、项目适配分析
《**项目观察**：…（`project_observations`，不与文献混引）。**工程推断**：…（`inference_steps`，并把 `dossier.warrants` 里该 claim 的 warrant 写成"证据→本项目结论"的显式桥，配 `target_conditions` 与边界——**不自造迁移理由**）。**待验证假设**：…（speculative）。》

## 七、推荐路线与阶段性实验
《给可执行推荐 + 首批验证实验；推荐强度如实（多为 moderate/工程判断，非文献 strong）。》

## 八、风险、证据缺口与停止条件
- **风险**：《各方案 risk claims》
- **未闭合缺口 / 覆盖局限**：《`coverage_limitations`：未获取 id、仅摘要 id、缺口、独立性未验证》
- **停止/复核条件**：《满足什么就推进/回退》
