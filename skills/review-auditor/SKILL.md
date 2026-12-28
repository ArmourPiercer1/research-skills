---
name: review-auditor
description: 对综述草稿做独立审计并把守硬闸——确定性层查孤儿引用/非全文核心引用/无据强结论/高风险比较词/范围过泛/覆盖局限缺失；语义层由独立子代理逐句核验引用证据是否真支撑论断、是否缺限定。产出 audit.json 裁决；不过闸不生成干净 review.md。Use when auditing a drafted literature/decision review before finalizing, verifying claims against evidence, or gating a report. 写作本身 → review-writer；组织论证 → literature-synthesis。
license: MITNC-1.0
---

# review-auditor

> **路径约定（跨 agent）**：`${SKILL_DIR}` = 本 `SKILL.md` 所在目录；`${SKILLS_ROOT}` = 所有 skill 的公共安装根（即 `${SKILL_DIR}/..`）。已配置依赖根时优先用 `rs run <skill> <script>`；文中的 `uv run --no-project` 是零配置兜底。直接调用脚本时请把这两个占位符替换为实际绝对路径（或先 export），不要硬编码 `~/.claude`。

综述质量的最后一道、也是**独立的**一道关。§15 那些毛病——引用了 abstract-only、"维数稳健"这类过强比较、把项目观察当文献共识、把条件性结论写成普适——单靠写作者自查挡不住（写的人和查的人是同一条思维链）。本 skill 用**两层审计 + 一道硬闸**把关，且审计器**与写作者不共享上下文**。

## 两层审计

### 确定性层（`audit.py scan`/`gate`）
纯规则、可复现、fail-closed：
- **引用审计**（内置，等价于 `litpool check --require-fulltext`）：孤儿引用（非 included）+ 非全文核心引用（included 但未获取全文）。
- **标记解析**：每个 `<!-- @claim C-xxx -->` 的 id 必须存在于 claim-ledger。
- **无据强结论**：每条 `strength=strong` 的 claim 必须有 `direct`+`acquired` 支撑。
- **高风险比较词**（表见 [references/high-risk-language.md](references/high-risk-language.md)）：命中句必须带**已裁定**（≥moderate 且有 direct 证据）的 claim 标记，否则 `comparative-unaudited`。
- **范围过泛**（启发式，见 [references/scope-rules.md](references/scope-rules.md)）：全称词陈述了一个**带 scope 的条件性 claim** → `overgeneralization`。
- **覆盖局限存在性**：报告必须有"覆盖局限"小节。

### 语义层（独立审计子代理）
逐句判断确定性规则判不了的（见 [references/claim-evidence-rules.md](references/claim-evidence-rules.md)）：引用的证据**是否真支撑**句中每个子论断、是否**缺限定条件**、是否**反向蕴含**、强结论是否无据。契约见 [references/auditor-subagent.md](references/auditor-subagent.md)，产物 `audit/claim-evidence-audit.json`（带 severity）。

## 独立性（关键）

审计子代理**由编排器另起**（不是写作子代理派生）、**全新上下文**、只按路径拿 `drafts/review-v1.md` + `review-dossier.json` + 规则文档——**从不拿到写作者的思维链**。结构上就无法"自己写、自己夸"。这是路线图 §10.5 的硬要求。

## 硬闸（`audit.py gate`）

```powershell
uv run --no-project python "${SKILLS_ROOT}/review-auditor/scripts/audit.py" gate `
  --draft "<wd>/drafts/review-v1.md" --claims "<wd>/synthesis/claim-ledger.json" `
  --ledger "<wd>/evidence/evidence-ledger.jsonl" --pool "<wd>/pool.json" `
  --subagent "<wd>/audit/claim-evidence-audit.json"
```

`gate` 跑确定性扫描 + 并入子代理的语义发现 → 写 `audit/audit.json`（`status/summary/gates/violations`）。**放行当且仅当**：零孤儿引用、零非全文核心引用、零无据强结论、零未裁高风险比较、覆盖局限段在、**零 high-severity**。任一不满足 → **非零退出**。放行/拦截是对子代理 JSON 的**确定性函数**（任一 high 即拦）——这是无法改 Claude Code harness 时"harness 级闸"的诚实近似。

## 剥标记 → 干净 review.md（`audit.py strip`）

```powershell
uv run --no-project python "${SKILLS_ROOT}/review-auditor/scripts/audit.py" strip `
  --draft "<wd>/drafts/review-v2.md" --audit "<wd>/audit/audit.json" --out "<wd>/review.md"
```

`strip` **只在 `audit.json` 为 pass 时**才去掉 `<!-- @claim -->` 标记生成 `review.md`——**干净的 review.md 不过审拿不到**。这把"必须过审"和"产出成品"绑死。

## 修订循环（至多两遍）
writer → `review-v1.md` → `gate`（失败给 violation 列表）→ writer 据列表**改一次** → `review-v2.md` → `gate` 复审 → 过则 `strip`。避免无约束自改。
