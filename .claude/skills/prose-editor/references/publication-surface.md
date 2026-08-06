# publication-surface — 人类版禁止出现的内部术语

> 与 `readability-auditor/references/internal-language-leakage.md` 同源（脚本常量 `SURFACE_BLACKLIST_STRONG/WEAK` 三处一致）。Fast Track（计划文档 §4.1 规则 1）：最终人类版 review.md 不得出现内部 schema 术语。

## 黑名单

| 档位 | 词 | 说明 |
| --- | --- | --- |
| STRONG | `claim_id` `dossier` `warrant` `warrants` `reader_question` `citation_budget` `sota_evidence_class` `fragmented_evidence` `@claim` `@strength` `message-map` `message_map` `text-plan` `text_plan` `machine audit view` `机器审计视图` | 内部机制词，人类读者不可见 |
| WEAK | `不再重复` `第二组织轴线` | 模板措辞残留，alert 级 |

## 人类版措辞对照（替换示例）

| 内部词 | 人类版 |
| --- | --- |
| claim C-02 的 warrant | 该判断成立的依据是…… |
| citation_budget | （引用密度约束，不出现在正文） |
| sota_evidence_class | 本领域证据碎片化、缺乏统一 benchmark |
| 第二组织轴线 | 横向对比改由比较表承担 |

## 附加：人类版条数上限（计划文档 §4.1 规则 2/3）

- 决策摘要核心发现 **3–5 条**；正文不重复论证摘要的每个结论。
- 比较表 **≤6 列**（`directness/主要边界/本项目角色` 3 固定 + 判据 ≤3）；超限拆"简表 + 附录 B 详细矩阵"。
- 完整引用集合可留在 hidden marker/sidecar（claim ledger），不要求全部重复出现在人类主文——但正文每条论断仍须可追溯。
