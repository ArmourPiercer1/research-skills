---
name: review-writer
description: 把 literature-synthesis 产出的 review-dossier.json 写成成稿综述——先 PLAN（reader-brief/message-map/text-plan/terminology-map，过 plan.py 计划闸）再 DRAFT 再受约束 REVISE；按 review_type 选模板，只做篇章组织与语言表达，不新增事实/引用、不改结论强度、不删限定。每个承证句附 claim 标记供审计。Use when writing up a literature or decision review from a synthesis dossier. 组织论证/定强度 → literature-synthesis；审计成稿事实 → review-auditor；审计可读性 → readability-auditor。
---

# review-writer

只负责**表达**：篇章规划、章节组织、语言、信息分层、表格与摘要、适配受众文体。**边界**（升级文档 §2.2/§3.2）——不得新增文献、新增事实、修改 claim strength、删除关键限定、把 tentative 写成确定、引入 dossier 里没有的比较或迁移理由。这些边界让"换个写作模型，事实与推荐不漂移"成立。

## 唯一事实源

`<wd>/synthesis/review-dossier.json`（[schema](../literature-synthesis/schemas/review-dossier.schema.json)）+ 一个模板 + 一份 writer-config（见 [references/writer-config.md](references/writer-config.md)）。**不读** pool、不读全文、不碰检索工具——你拿到的就是论证骨架，含 `claims / warrants / claim_relations / terminology / reader_model / comparison.cells`。

## 三个模式：先 plan、再 draft、再受约束 revise

现系统能保证综述**正确**，但会放行"正确但难读"——把 dossier 里所有 claim 尽量压进正文（超长段、引用墙、限定淹没主线）。所以写作拆成三段，先规划成一等磁盘产物、过闸，再动笔（升级文档 §3.1/§3.4）。

### 1. PLAN — 先出可审计的篇章计划（不写正文）

读 dossier，产出到 `<wd>/writing/`（都是**呈现层**，不得改写事实）：

| 产物 | 内容 | schema |
| --- | --- | --- |
| `reader-brief.json` | 主/次读者、先验知识、阅读目标、2/10/30 分钟三层阅读路径 | [reader-brief](schemas/reader-brief.schema.json) |
| `message-map.json` | 一句话结论 + 3–5 条 takeaway（各绑 claim_id）+ 最大不确定性 + 推荐动作 + do-not-overstate | [message-map](schemas/message-map.schema.json) |
| `text-plan.json` | 一条主组织轴线；每节 reader_question + takeaway；每段一张卡：**单一修辞角色** + 主题句 + claim_ids + 引用预算 | [text-plan](schemas/text-plan.schema.json) |
| `terminology-map.json` | 术语首次出现在哪节、怎么加注（**只放置、不重定义**，定义在 dossier.terminology） | [terminology-map](schemas/terminology-map.schema.json) |
| `narrative-plan.json` *(仅 selection_v1)* | **主叙事选择**：为 100% claim 定去向（正文/表/附录/仅审计/省略）+ 3–6 条核心论证 + 宽表拆分合同 | [narrative-plan](schemas/narrative-plan.schema.json) |

段落修辞角色枚举（每段恰一个 primary、至多一个 secondary）：`orientation / main_claim / evidence / comparison / mechanism_or_warrant / counterevidence / boundary / project_implication / transition / section_takeaway`。一段承担三种以上方法族或两个以上互不从属的主结论 → 必须拆段。

**两种规划模式（读 `dossier.writing_pipeline.narrative_planning`，默认 `legacy`）**：
- **`legacy`（默认）**：现有流程——直接产 reader-brief/message-map/text-plan/terminology-map，`plan.py check` 用现有覆盖规则（每条 claim 进某段或 `omitted_claims`）。
- **`selection_v1`（Narrative Selection v1，plan doc 20260807）**：**draft 之前先做信息选择**。次序 = 先 `reader-brief` → 再起 **narrative-planner 子代理**（按 [references/narrative-planner.md](references/narrative-planner.md)，只读 dossier）产 `narrative-plan.json` → 再据它**派生** `message-map`/`text-plan`/`terminology-map`。`message-map` 每条 takeaway 绑一条 core argument、只用 `summary_eligible` claim、`one_sentence_answer` 与 narrative plan 一致；`text-plan` 每节声明 `surface`/`argument_ids`/`reader_enters_knowing`/`reader_leaves_knowing`/`heading_level`，正文段只用 main_narrative claim，audit_only/omit claim 不得出现。成稿前多两道闸：`plan.py check`（selection 分支）+ 独立**语义提纲闸** `plan.py outline-gate`。**fail-closed**：跑不出通过的 narrative plan 就停、须显式改回 legacy，不静默降级。

**计划闸（fail-closed，非零即停）**——先过闸才准 draft：

```powershell
uv run --no-project python "${HOME}/.claude/skills/review-writer/scripts/plan.py" check `
  --dossier "<工作目录>/synthesis/review-dossier.json"   # 默认从此推出 <工作目录>/writing/；自动按 dossier.writing_pipeline 选 legacy/selection_v1 分支

# selection_v1 追加：独立子代理产 writing/semantic-outline-audit.json 后，过语义提纲闸
uv run --no-project python "${HOME}/.claude/skills/review-writer/scripts/plan.py" outline-gate `
  --plan-check "<工作目录>/writing/narrative-plan-check.json" `
  --semantic  "<工作目录>/writing/semantic-outline-audit.json"
```

强制（legacy）：**claim 覆盖 100%**（每条 dossier claim 要么进某段，要么进 `text-plan.omitted_claims` 且写明理由）、每节有 reader_question+takeaway、每段角色 ∈ 枚举、承证段有整数 citation_budget、message-map 3–5 条 takeaway 且各 claim 存在、terminology-map 不带 definition。**selection_v1 追加**：100% claim disposition（恰一条、去向×优先级合法）、3–6 核心论证且 core claim 唯一 primary argument、depends_on 无环、比较判据主/附分区完整、message-map/text-plan 与 narrative plan 交叉对齐、标题层级不跳级、每 main_narrative 节有知识增量，且语义提纲闸零 high。**语义**（角色是否名副其实、单轴、≤3 方法族）不在这里判——交 readability-auditor。

### 2. DRAFT — 严格照 text-plan 写 `drafts/review-v1.md`

**两步（Fast Track 摘要后置，均在 v1 内完成）**：

1. **先写正文**：只据 `review-dossier.json` + `text-plan.json` + 模板成稿——每段以其 `topic_sentence` 起句、只完成其 `role` 一件事、引用不超 `citation_budget`；一条 claim 可写成多句、不得为"简洁"合并语义不同的 claim；限定条件不得删。保留下面三条硬约定。
2. **再写决策摘要**（§0）：正文完成后，**依据最终正文压缩**写摘要（不是 message-map 字段机械拼接）；每条结论须可定位至正文某处，claim 绑定来自 message-map。

> **为什么必须 v1 内两步**：`readability.py scan_protection`（v2 轮 `--baseline`）不允许 v1→v2 增删 `@claim` 标记集。摘要结论若拖到 v2 才加/删，会触发 `marker-set-changed` 拦停。摘要措辞可在 revise 轮重写，但每条 takeaway 的 **claim 绑定必须保持不变**。

> **selection_v1 追加约束（信息选择在 v1 生成前已定）**：draft 严格照 `narrative-plan.json` 的去向落字——`audit_only`/`omit_with_reason` claim **绝不进正文/摘要/表**（其标记不得出现在 draft）；`appendix` claim 只进附录、不在正文重证；`comparison_table` claim 主要在表格实现、正文至多一句结论性引用；主表只放 `comparison_strategy.main_table_criteria`，完整判据进附录 B。这样 v1→v2 无需大删 claim，`marker` 保护逻辑不放宽。draft 后 `readability.py gate --narrative-plan …` 会审计去向是否被兑现（§10）。

### 3. REVISE — 只按 violation 改一次 → `drafts/review-v2.md`

两审计（事实 review-auditor ∥ 可读性 readability-auditor）产出后，主控用 `plan.py combine` 合成 `writing/combined-violations.json`；据它**受约束修订**（分段/拆句/调序/加导航句/移机器清单进附录/生成 dossier 已定义的表——**禁**新增 claim、改 strength、删 uncertainty、替换引用、改数字），并写 `writing/revision-log.json`（每 violation 记 action + `citations_preserved`/`strength_preserved`）。`plan.py revlog` 校验：每 high violation 已处理、每笔编辑保引用与强度。**不做无约束自改。**

**Fast Track 编辑建议（可选采纳，非闸）**：当 `protocol.writing_pipeline.readability_pipeline == "external_fastpath"`（或 writer-config 的 `readability_pipeline: external_fastpath`）时，主控在双审计后、本修订前，会先起 global-logic-reviewer（跨节）与 prose-editor（句级）两个只读诊断角色，产出 `writing/global-edit-plan.json` 与 `writing/prose-review.json`。本模式**按 critical→important→minor 优先级选择性采纳**（最多 ~5 全局 + ~20 句级），采纳记录写 `writing/edit-log.json`（`citations_preserved`/`strength_preserved` 与 revision-log 对齐，供 A/B 统计采纳率）；**编辑建议不进 `combined-violations.json`、不进 `revision-log` 必填项**——双闸通过是硬要求，编辑建议是锦上添花，冲突时放弃建议、不绕过闸。摘要措辞按最终正文重写，绑定不变（见上）。

## 按 review_type 选模板

| review_type | 模板 | 状态 |
| --- | --- | --- |
| `decision_review` | [templates/decision-review.md](templates/decision-review.md) | 完整（决策备忘；比较矩阵读 `comparison.cells`） |
| `state_of_the_art` | [templates/state-of-the-art.md](templates/state-of-the-art.md) | 完整，按 `header.sota_evidence_class` 分 benchmark/fragmented-evidence/decision-landscape 三型（§13） |
| `narrative_review` | [templates/narrative-review.md](templates/narrative-review.md) | 完整（经典主题综述，默认回退） |
| `scoping_review` | [templates/scoping-review.md](templates/scoping-review.md) | 骨架（回退叙事） |
| `systematic_mapping` | [templates/systematic-mapping.md](templates/systematic-mapping.md) | 骨架 |

## 三条硬约定（draft/revise 都守）

1. **报告头**：开篇必须声明 **报告类型 / 目的 / 受众 / 结论适用范围**（来自 `dossier.header`）——回答"这份报告为什么写、为谁写、用于什么决策"。
2. **claim 标记**：每个承证句**句尾**附惰性标记 `<!-- @claim <claim_id> @strength <strength> -->`（渲染不可见、供审计 grep）。引用写 `[@pool_id]`，取自该 claim 的 `dossier.citations`（多篇用 `[@a; @b]`）。审计过后由 `audit.py strip` 去掉标记生成干净 `review.md`——**不过审就没有干净成品**。
3. **三通道显式标签**：`dossier` 区分文献证据 / 项目观察 / 工程推断 / 待验证假设——写作时**保持标签**、绝不用同一引用语法混写；工程推断类 claim 必须把 `dossier.warrants` 里的 warrant（证据→结论的桥）写进正文，**不得自造迁移理由**；强度弱的 claim（tentative/speculative）措辞相应保守。

## 覆盖局限

结尾"覆盖局限"小节**必写**，内容来自 `dossier.coverage_limitations`：未获取全文的 id、仅摘要的 id、未闭合缺口、独立性未验证 caveat。**完整未获取 ID 清单进附录**、正文只给计数与"哪些主题因而证据偏薄"（§1 原因九）。缺这节审计会 `missing-coverage-limitations` 拦停。
