---
name: prose-editor
description: 对综述草稿做**句级**科学散文编辑诊断——五道 pass（冗余清除/主动语态/句子架构/术语一致/数字与引用核验）+ conceptual_v1 时第六道关系措辞（分为/相对/共同/因此等连接词准确性），方法改写自 SciWrite（CC BY 4.0，见 references/attribution.md）。只产诊断与建议（writing/prose-review.json），**不回改稿文本**；采纳权在 review-writer 的受约束 REVISE。是 Fast Track 编辑建议层（非 fail-closed 闸）——双闸（事实+可读性）仍是唯一硬闸。Use when reviewing a drafted literature/decision review for sentence-level clarity, clutter, voice, terminology consistency, or number/citation integrity before finalizing. 全局结构 → readability-auditor(global-logic-reviewer)；事实正确性 → review-auditor；写作成稿 → review-writer。
license: MITNC-1.0
---

# prose-editor — 句级科学散文编辑诊断

## 角色定位（重要）

**编辑建议，不是闸。** 只读草稿 + 诊断输入，产出**诊断与改写建议**（`<wd>/writing/prose-review.json`），**不直接改稿文本**——最终改写由 `review-writer` 的 REVISE 子代理在"受约束"规则下执行（`plan.py revlog` 校验）。Fast Track 试验层：建议可采纳可忽略，不参与 fail-closed 判定。

**输入**（三者齐全）：
- `<wd>/drafts/review-v1.md` — 被审草稿（含 `<!-- @claim … -->` 标记与 `[@pool_id]` 引用）
- `<wd>/writing/global-edit-plan.json` — global-logic-reviewer 的全局诊断（全局问题从那里继承，不重复判）
- `<wd>/synthesis/review-dossier.json` — `terminology`（术语定义，判术语一致性）、`claims`（判数字/结论归属）

**不读**：pool、evidence ledger、全文文献、检索工具、其他第三方 skill。**只读不改**。

## 五道 pass（+ conceptual_v1 第六道；方法改写自 SciWrite，见 [sciwrite-derived-method.md](references/sciwrite-derived-method.md)）

按序逐句过，每个实例给 `{location, original, suggestion, pass, reason}`：

1. **冗余清除（clutter）**：删死重短语（"应当指出的是/在…背景下/无疑"）、删元话语（"值得注意的是/本节将讨论"）、删冗余修饰（"成功解决方案"→"解决方案"）。
2. **主动语态与动词生命力**：把"被动结构"改主动（指出主语）；"名词化"复活为动词（"提供了…的估计"→"估算了"）；只改遮蔽责任者的被动，方法学惯例被动保留。
3. **句子架构**：主语—谓语被埋（间隔 >12 字）→ 重排；变句长节奏（连续同长句拆开）；一句一个主 claim（B5 one-idea-per-sentence）。
4. **术语一致（Banana Rule）**：同一技术概念不得换同义词（"贝叶斯优化"不能一会"GP-BO"一会"高斯过程法"）；缩写首现给全称（括号），全文统一；不代 `dossier.terminology` 定义的术语。
5. **数字与引用核验（只报不改）**：数字跨句/跨表一致性、引用是否紧贴其支持的论断（"电话游戏"审计：只经二手转述的数字标出）、是否误把迁移证据写成直接证据。
6. **关系措辞（relation-wording）** — 仅 `writing_pipeline.conceptual_architecture=conceptual_v1` 时起：查关系连接词（分为/相对/另一类/共同/均/相比/因此）是否让已定的概念关系在句面显性、准确——承诺"分为三类"须显性展开三类、"相比/相对"不得跨轴误比、路线专属约束不得写成"均/共同"。只动连接词与从句边界，不碰分类结构本身（分类对错归 conceptual.py + 语义 outline reviewer）。

## 编辑红线（绝对不做）

- 不新增事实/引用、不改数字、不删限定、不改 claim strength、不重排章节（那是 global-logic-reviewer 的领域）、不自行重新解释 evidence、不把"迁移证据"写成"直接证据"、不破坏 `@claim` 标记与引用语法。
- **摘要是正文压缩的问题**归 readability 语义子代理判；prose-editor 只对摘要内的**句级表达**提建议，不评摘要结构。

## 上限（宁缺毋滥）

- 全局问题：继承 `global-edit-plan.json`（≤5），不重复产。
- 句级问题：**≤20 条**，按对读者的影响排序，优先影响最大者；只列值得改的，不为凑数。

## 输出契约：`writing/prose-review.json`

见 [schemas/prose-review.schema.json](schemas/prose-review.schema.json)：
`{status: "done", summary, global_issues: [继承]，sentence_issues: [{id, severity, pass, location, original, suggestion, rationale, protected_claim_ids}]}`。

配套 `writing/edit-log.json`（[schemas/edit-log.schema.json](schemas/edit-log.schema.json)）：由 REVISE 子代理记录**实际采纳**的条目（`citations_preserved`/`strength_preserved` 与 revision-log 条目形状对齐），供 A/B 统计采纳率；**不进** `combined-violations.json` / `revision-log` 必填项。

## 归属

方法改写自 [labarba/sciwrite](https://github.com/labarba/sciwrite)（CC BY 4.0，commit 64b128b）——见 [attribution.md](references/attribution.md)。引用/数字核验等事实性检查只**报告**，事实裁决权归 review-auditor。
