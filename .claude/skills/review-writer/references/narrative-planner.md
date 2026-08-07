# narrative-planner — 主叙事选择与信息去向（Narrative Selection v1）

> 仅当 `dossier.writing_pipeline.narrative_planning == "selection_v1"` 时执行。这是 review-writer PLAN 阶段的**新增前置产物**：在写任何正文之前，先决定**哪些 claim 进主叙事、表格、附录或仅留审计**，并把进主文的 claim 组织成 **3–6 条核心论证**。产出 `<wd>/writing/narrative-plan.json`（[schema](../schemas/narrative-plan.schema.json)），过 `plan.py check`（selection_v1 分支）与成稿前语义提纲闸后，`message-map.json` / `text-plan.json` 由它派生。

## 为什么要它（两次真实任务的结论）

Fast Track 稳定改善了**局部**句法与连接，但**总体结构与信息选择基本未变**——因为现流程把**完整** `review-dossier.json` 交给 writer，`plan.py check` 只要求每条 claim "进某段或列入 omitted"，没有正式的信息去向、主论证树或成稿前语义闸。本角色只解决这一个根问题：

> **完整 claim ledger → 人类主文所需 claim 子集 → 3–6 条核心论证 → 各节知识增量 → 表格与附录分工。**

## 角色边界（重要）

- **这是呈现层决定，不是事实**（§3.1）：claim 是否为真、强度如何属于 synthesis；claim 是否进主文取决于**受众/目的/体裁/篇幅**。因此 disposition **只写进 `writing/narrative-plan.json`**，**绝不**回写 `synthesis/claim-ledger.json`——同一 dossier 可对导师/开发/合作方生成不同报告。
- **不新增事实/引用、不改 strength、不删限定**——你只是给已有 claim 分配去向与组织主线。
- `omit_with_reason` **不得**用来掩盖 disconfirming/qualifying 证据；省略重要反证会被语义提纲闸判 high。

## 唯一输入

`<wd>/synthesis/review-dossier.json`（含 `claims / strength / warrants / claim_relations / comparison.cells / coverage_limitations / writing_pipeline`）。**不读** pool、全文、检索工具。

## 五件产物（都进 `narrative-plan.json`）

### 1. `claim_dispositions` — 为 **100% dossier claim** 各指定恰一条去向

每条 dossier claim **有且仅有一条** disposition（缺、重、非法组合都会被 `plan.py check` 拦停）。字段：

| 字段 | 说明 |
| --- | --- |
| `primary_destination` | `main_narrative` / `comparison_table` / `appendix` / `audit_only` / `omit_with_reason` |
| `priority` | `core` / `supporting` / `detail` / `traceability` |
| `summary_eligible` | 是否可作 message-map takeaway 的依据（`audit_only`/`appendix`/`omit_with_reason` 必为 `false`） |
| `primary_argument_id` | `priority=core` 时**必填**，绑定到某条 core argument |
| `reason` | `omit_with_reason` 时**必填** |

**destination 语义**（§5.2）：
- **main_narrative**：必进正文≥1 次；`core` 须绑一条 core argument；可作 takeaway；保留 marker/引用/限定。
- **comparison_table**：主要在主表或附录详细矩阵实现；表格单元格保留 citation 与隐藏 claim marker；正文只用一两句解释表格结论，**不重复整张矩阵**。
- **appendix**：只进附录；不作 takeaway；正文不重新完整论证。
- **audit_only**：不进人类报告；不得出现在 draft marker 集/引用/text-plan；仍留在 ledger/dossier/审计链。
- **omit_with_reason**：不进报告；须填明确 reason；不得作 takeaway；不得是某 core argument 的唯一 core claim。

**priority × destination 合法组合**（§5.3，`plan.py check` 强校验）：

| priority | 允许 destination |
| --- | --- |
| core | main_narrative / comparison_table |
| supporting | main_narrative / comparison_table / appendix |
| detail | comparison_table / appendix / omit_with_reason |
| traceability | appendix / audit_only / omit_with_reason |

### 2. `core_arguments` — 把主文 claim 组织成 **3–6 条核心论证**

数量下/上限来自 `dossier.writing_pipeline.narrative_selection.min/max_core_arguments`（默认 3–6）。每条（§5.4）：
- 至少一个 `core_claim_id`；**每个 core claim 只能有一个 primary argument**；
- `supporting_claim_ids` 每条至多归属一个 primary argument；跨 argument 复用只能通过显式 `cross_reference_claim_ids`，**不复制完整论证**；
- `thesis` 必须服务 `one_sentence_answer`；`reader_nugget` = 读者离开该论证记住的一句话；
- `depends_on` 形成**有向无环图**（无环，且约束 text-plan 节序）；
- engineering_assessment 作 core claim 时，其 dossier warrant 与 boundary 必须可定位。

### 3. `comparison_strategy` — 宽表拆分从 prompt 提示升级为 plan 合同（§5.5）

当 `len(dossier.comparison.criteria) > max_main_table_criteria`（默认 3）时**必须**：
- `main_table_criteria` ≤ 上限（选与读者决策最相关的判据）；
- `appendix_criteria` = 其余全部判据；
- 两集合**不重叠**、**并集 = dossier.comparison.criteria**。

主表只承载首要判据支持决策，完整矩阵进附录；正文不再写第二套完整横向比较散文。

### 4. `appendix_strategy` — 只进附录的 claim 及其用途（不改主结论的技术细节）。

### 5. 叙事种子字段：`central_question` / `one_sentence_answer` / `organizing_axis`（全文唯一主线）。

## 派生与交叉校验（下游 PLAN-B）

产出 narrative plan 后，`message-map.json` 与 `text-plan.json` **由它派生**并被 `plan.py check` 交叉校验：
- message-map 的每条 takeaway 绑定一条 core argument，只用 `summary_eligible=true` claim，`one_sentence_answer` 与本文件一致；
- text-plan 每节声明 `surface` / `argument_ids` / `reader_enters_knowing` / `reader_leaves_knowing` / `heading_level`；正文段只用 main_narrative claim，audit_only/omit claim 不得出现，每条 core argument 至少由一节实现，节序尊重 `depends_on`。

细则见 [review-writer/SKILL.md](../SKILL.md) 的 PLAN 段与 [text-plan schema](../schemas/text-plan.schema.json) / [message-map schema](../schemas/message-map.schema.json)。

## 闸

```powershell
uv run --no-project python "${HOME}/.claude/skills/review-writer/scripts/plan.py" check `
  --dossier "<工作目录>/synthesis/review-dossier.json"    # selection_v1 自动切换分支，默认从此推出 <工作目录>/writing/
# 产 writing/narrative-plan-check.json + writing/narrative-metrics.json；非零即停
```

零违规才准进入语义提纲闸与 draft。**fail-closed**：跑不出通过的 narrative plan 就停、结构化报告，不静默降级到 legacy。
