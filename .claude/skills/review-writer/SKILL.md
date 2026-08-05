---
name: review-writer
description: 把 literature-synthesis 产出的 review-dossier.json 写成成稿综述——按 review_type 选模板（decision_review 决策备忘 / narrative 主题综述 / scoping / mapping / SOTA），只做章节组织与语言表达，不新增事实/引用、不改结论强度、不删限定。每个承证句附 claim 标记供审计。Use when writing up a literature or decision review from a synthesis dossier. 组织论证/定强度 → literature-synthesis；审计成稿 → review-auditor。
---

# review-writer

只负责**表达**：章节组织、语言、信息压缩、表格与摘要、适配受众文体。**边界**（路线图 §8.1）——不得新增文献、新增事实、修改 claim strength、删除关键限定、把 tentative 写成确定、引入 dossier 里没有的比较。这些边界让"换个写作模型，事实与推荐不漂移"成立。

## 唯一输入

`<wd>/synthesis/review-dossier.json`（[schema](../literature-synthesis/schemas/review-dossier.schema.json)）+ 一个模板 + 一份 writer-config（见 [references/writer-config.md](references/writer-config.md)）。**不读** pool、不读全文、不碰检索工具——写的人拿到的就是论证骨架。

## 按 review_type 选模板

| review_type | 模板 | 状态 |
| --- | --- | --- |
| `decision_review` | [templates/decision-review.md](templates/decision-review.md) | 完整（§15 决策报告靶子） |
| `narrative_review` | [templates/narrative-review.md](templates/narrative-review.md) | 完整（= 经典主题综述，默认回退） |
| `scoping_review` | [templates/scoping-review.md](templates/scoping-review.md) | 骨架（本轮不特化，回退叙事处理） |
| `systematic_mapping` | [templates/systematic-mapping.md](templates/systematic-mapping.md) | 骨架 |
| `state_of_the_art` | [templates/state-of-the-art.md](templates/state-of-the-art.md) | 骨架 |

## 三条硬约定

1. **报告头**：开篇必须声明 **报告类型 / 目的 / 受众 / 结论适用范围**（来自 `dossier.header`）——回答"这份报告为什么写、为谁写、用于什么决策"。
2. **claim 标记**：每个承证句**句尾**附惰性标记 `<!-- @claim <claim_id> @strength <strength> -->`（渲染不可见、供审计 grep）。引用写 `[@pool_id]`，取自该 claim 的 `dossier.citations`（多篇用 `[@a; @b]`）。审计过后由 `audit.py strip` 去掉标记生成干净 `review.md`——**不过审就没有干净成品**。
3. **三通道显式标签**：`dossier` 里区分了文献证据 / 项目观察 / 工程推断 / 待验证假设——写作时**保持标签**（"文献证据：…""项目观察：…""工程推断：…""待验证假设：…"），绝不用同一引用语法混写；强度弱的 claim（tentative/speculative）措辞相应保守。

## 覆盖局限

结尾"覆盖局限"小节**必写**，内容来自 `dossier.coverage_limitations`：未获取全文的 id、仅摘要的 id、未闭合缺口、以及**独立性未验证**的 caveat。缺这节审计会 `missing-coverage-limitations` 拦停。

## 两遍上限

writer → `drafts/review-v1.md` → review-auditor 出 violation 列表 → 据表**改一次** → `drafts/review-v2.md` → 复审。不做无约束自改。
