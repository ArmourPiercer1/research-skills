# conceptual-architecture-v1 — 概念结构改善基准 + UED 回归夹具

> 对应 plan doc `docs/third-party-suggestions/20260810-research-skills-next-stage-conceptual-architecture-rhetorical-signaling-plan.md`（§20/§28/§29/§30/WP9）。本目录固定一份 **known-bad 概念组织文段** 与其 **planned 正确架构**，给出 `conceptual_v1` 成品该如何在概念结构上优于纯 selection_v1 的可测判据。**不重跑模型**——脚本与判据可复现，模型输出留待人工 A/B。

## 目录

```
ued-misorientation/
  dossier.json                         conceptual_v1 dossier（11 claim，comparison 4 判据 4 路线）
  text-plan.json                       篇章计划（S1 simple；S3 complex→conceptual_structure_id=CA-S3）
  expected-conceptual-architecture.json  planned 正确架构（2 轴 observable/inference + 4 routes + 5 commitments + 6 signal）
  good-draft.md                        正样本草稿：reader-map 在前、三 observable bold lead-in、路线写成 observable×mechanism、PED 归采集层、caveat 在排名前、表 ≤6 列
  problem-passage.md                   FROZEN known-bad 文段（十种概念组织缺陷，供语义 auditor 回归）
  human-rubric.md                      六维 1–5 分 + 五题冷读者任务 + 成功判据
  conceptual-reconstruction-probe.md   冷读者重建探针（fixture 具体答案键）
expected-findings.json                 A/B 指标 + L1-L12 / CN / S1-S10 负样本矩阵 + runs[] 模板
```

## 确定性验证（离线、可复现，无需模型）

```powershell
# 1) 概念结构闸（conceptual_v1）——应 pass
uv run --no-project python "${HOME}/.claude/skills/review-writer/scripts/conceptual.py" check `
  --dossier ued-misorientation/dossier.json `
  --architecture ued-misorientation/expected-conceptual-architecture.json `
  --text-plan ued-misorientation/text-plan.json

# 2) 概念指标
uv run --no-project python "${HOME}/.claude/skills/review-writer/scripts/conceptual.py" metrics `
  --architecture ued-misorientation/expected-conceptual-architecture.json

# 3) 成稿后概念兑现审计（对 good-draft.md）——概念子集应零 high
uv run --no-project python "${HOME}/.claude/skills/readability-auditor/scripts/readability.py" gate `
  --draft ued-misorientation/good-draft.md --text-plan ued-misorientation/text-plan.json `
  --dossier ued-misorientation/dossier.json `
  --conceptual-architecture ued-misorientation/expected-conceptual-architecture.json
```

> 注：good-draft.md 只覆盖 S3 概念节，不是完整可发布报告；`readability.py gate` 的整体状态可能因无关的 `missing-decision-snapshot` 等结构项 FAIL——本夹具只断言 **概念类 violation**（missing-reader-map / enumeration-under-signaled / comparison-caveat-too-late / conceptual-architecture-missing）的有无。

完整负样本矩阵 L1–L12（conceptual.py check，每处恰一变异）+ CN 系列（readability 概念草稿变异）由单测覆盖：

```powershell
uv run --no-project python -m unittest discover -s .claude/skills/review-writer/tests
```

## known-bad 文段的语义识别（§29；由语义 outline reviewer 判，非确定性）

`problem-passage.md` 是 FROZEN 回归样本，含十种概念组织缺陷。语义 outline reviewer 的 Conceptual Coherence checks 应报出（对照 `expected-findings.json` 的 `semantic_matrix` S1–S10 / §20.5）：taxonomy-promise-drift、false-dichotomy（特征检测 vs 匹配）、pipeline-stage-mixing（PED 入 inference 段）、output-operator-conflation（反演 vs 打分）、comparison-caveat-too-late、scope-overgeneralization、enumeration-under-signaled 等。

## 真实任务 A/B（§30/WP9；模型级由用户执行）

同一 UED 调研任务出两版成品对比：

```
A = selection_v1 成品   vs   B = selection_v1 + conceptual_v1 成品
```

**归因纪律**：B 组**只加** conceptual_v1，不得同时引入 section packets / compression / adaptive scaffolding（plan §27 WP9），否则改善无法归因于概念架构。

### 记录字段（对照 human-rubric.md + conceptual-reconstruction-probe.md）

冷读者六维分（classification clarity / axis stability / method composition clarity / comparison validity / paragraph logical focus / visual navigability）+ 五题任务正确率 + planned-vs-reconstructed 匹配 + 三闸状态。客观量（`conceptual.py metrics`、`readability.py gate --conceptual-architecture` 的概念 violation 数）离线取；主观量（能否画出方法地图、跨轴混淆）人工填入 `expected-findings.json` 的 `runs[]`。

> **不以更短为 KPI**（§32/§35）：修订后段落可能字符持平甚至略增；只要从「混层长段」变成「三类 observable + 四路线 crosswalk + 明确 PED 层级」，即为本阶段的成功。
