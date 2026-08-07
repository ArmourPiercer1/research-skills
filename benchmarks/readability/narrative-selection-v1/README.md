# narrative-selection-v1 — 结构化改善基准 + 生产 smoke test

> 对应 plan doc `docs/third-party-suggestions/20260807-0-research-skills-next-stage-narrative-selection-plan.md`（§17 真实任务验收 / WP7 轻量生产 smoke test）。本目录是 **Narrative Selection v1** 的确定性夹具 + 两次真实任务的 A/B 记录模板。它**不重跑模型**——它固定一份可复现的 selection_v1 计划链，并给出成品该如何在结构上优于纯 Fast Track 的可测判据。

## 目录

```
fixtures/
  dossier.json          selection_v1 dossier（= ued-autocenter-v2 + writing_pipeline 投影；6 claim，5 比较判据→触发拆表）
  narrative-plan.json   正样本主计划（6 claim 全 disposition、3 核心论证、比较拆分）
  message-map.json      由 narrative-plan 派生的摘要（4 takeaway，各绑 core argument + summary_eligible claim）
  text-plan.json        派生篇章计划（每节 surface/argument_ids/knowledge deltas/heading_level）
  reader-brief.json     读者画像
  terminology-map.json  术语放置层
  draft-v1.md           正样本草稿（承证句带 @claim 标记，供 readability --narrative-plan 审去向）
expected-structural-changes.json   A/B 结构指标与闸期望
```

## 确定性验证（离线、可复现，无需模型）

```powershell
# 1) 计划闸（selection_v1）——应 pass
uv run --no-project python "${HOME}/.claude/skills/review-writer/scripts/plan.py" check `
  --dossier fixtures/dossier.json --writing fixtures --out $env:TEMP\npc.json

# 2) 提纲闸——plan-check pass + 语义零 high 应 pass（先造一份零-high 的 semantic-outline-audit.json）
uv run --no-project python "${HOME}/.claude/skills/review-writer/scripts/plan.py" outline-gate `
  --plan-check $env:TEMP\npc.json --semantic <零high的语义审计.json>

# 3) 可读性去向审计（对 draft-v1.md）——应 pass（零 high）
uv run --no-project python "${HOME}/.claude/skills/readability-auditor/scripts/readability.py" gate `
  --draft fixtures/draft-v1.md --text-plan fixtures/text-plan.json --dossier fixtures/dossier.json `
  --narrative-plan fixtures/narrative-plan.json --message-map fixtures/message-map.json
```

完整负样本矩阵 N1–N20（每个恰一处变异、断言对应 violation code）由两套单测覆盖：

```powershell
uv run --no-project python -m unittest discover -s .claude/skills/review-writer/tests
uv run --no-project python -m unittest discover -s .claude/skills/readability-auditor/tests
```

## 真实任务 smoke test（§17；模型级 A/B 由用户执行）

**不要求统计显著性。** 取两份真实 dossier（① 现有 UED dossier；② 第二个已观察到类似局部改善的真实任务），各出两版成品并对比：

```
当前 Fast Track 成品   vs   Fast Track + selection_v1 成品
```

### 硬条件（§17.1，两份都须满足）

```
synth.py check = pass ; plan.py check = pass ; outline-gate = pass ;
factual gate = pass ; readability gate = pass ; surface = pass
citation mismatch = 0 ; number drift = 0 ; strength drift = 0 ;
internal schema leakage = 0 ; audit-only / omitted leakage = 0
```

### 结构条件（§17.2，至少满足四项）

见 `expected-structural-changes.json` 的 `ab_indicators`——主文 claim 数低于 dossier 总数、主表 ≤6 列、无标题层级缺口、核心论证 3–6 条、摘要 takeaway 全部可回到 core arguments、附录承担详细矩阵、同一结论不在多节完整重证、每主体章节有明确知识增量、人工感受不再只是"原稿局部改句"。

### 记录字段（每份任务两版各记一次）

`是否可直接使用 / 人工修改分钟数 / 主文 claim 数 / destination counts / core argument 数 / 主表列数 / 是否仍有明显重复 / factual·readability·surface gate 状态`。可由 `plan.py metrics`（destination_counts、core_argument_count、main_table_criteria_count、main_narrative_ratio）+ `readability.py gate --narrative-plan`（去向兑现）离线取大部分客观量；"可直接使用/修改分钟数/主观重复感"由人工填。

> **模型级 A/B 说明**：本目录只提供确定性夹具与可测判据；B 组（selection_v1 实际重跑）需要跑写作模型，由用户在真实任务上执行并把上述字段填进 `expected-structural-changes.json` 的 `runs[]`。这与 `../ued-autocenter-v2/` 的处理一致——脚本与判据可复现，模型输出留待人工 A/B。
