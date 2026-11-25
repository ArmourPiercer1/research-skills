---
type: narrative_review
title: "<主题> — 文献综述"
purpose: "<为什么写、为谁写> (dossier.header)"
date: "<YYYY-MM-DD>"
claim_scope: "允许: <...> / 不允许: <...>"
---

> **写作指引（完稿后连同本行删除）**：只从 `review-dossier.json` 写；引用 `[@pool_id]` 取自各 claim 的 `citations`（多篇 `[@a; @b]`）；每个承证句尾附 `<!-- @claim <id> @strength <s> -->`；逐主题（概念）横读综合，不逐篇罗列；不新增事实/引用、不改 strength、不删限定。
>
> **selection_v1（当 `dossier.writing_pipeline.narrative_planning == selection_v1`）**：**章节以 `text-plan` 为准**——本模板只固定保留摘要、范围与覆盖局限框架；主题综合各节标题/顺序读 `text-plan.sections`，**Markdown 标题层级由 `text-plan.heading_level` 给出且只逐级增加**（禁跳级）。摘要只用 `summary_eligible` 的 claim；`audit_only`/`omit_with_reason` claim 绝不落任何区域；无比较证据时不硬造比较表。

# <主题> — 文献综述

**报告类型**：主题综述（narrative review）· **目的**：<…> · **受众**：<…> · **结论适用范围**：<…>

## 摘要
《3–6 句：这一主题研究什么、主流路线有哪几条、当前共识与主要分歧、最大缺口。》

## 一、研究问题与范围
- **聚焦问题**：《`dossier.header.question`》
- **子问题**：《`sub_questions`》
- **检索与滚雪球范围**：《库、时间窗、轮数、预算与实际命中》

## 二、方法与维度对比
《按概念横读，方法/维度对比；每格论断带 `[@id]` 与标记。可由 `matrix.md` 改写成叙述。》

## 三、主题综合
《**逐概念横读**成文，综合多篇：`早期多采用 X [@a; @b]，近期转向 Y [@c]`。每子主题一段；每条论断挂强度与标记。》

### 3.1 《概念/主题 A》
### 3.2 《概念/主题 B》

## 四、共识与冲突
- **共识**：《被多篇独立文献支持的结论 [@…; @…]（注意独立性 caveat）》
- **冲突/分歧**：《相反证据，谁 [@…] vs 谁 [@…]，可能原因》

## 五、缺口与展望
《未覆盖 / 证据薄弱 / 方法局限；有价值的后续方向（如属推断则标 speculative）。》

## 六、覆盖局限
《`coverage_limitations`：未获取全文 id、仅摘要 id、未闭合缺口、独立性未验证 caveat。**必写**。》

## 参考文献
《included 条目，与 `[@id]` 一一对应；可由 `reading-list.md` 生成。》
