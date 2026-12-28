---
name: readability-auditor
description: 对综述草稿做独立**可读性**审计并把守第二道硬闸——确定性层查段落/句子/括号/引用密度、决策摘要缺失、须有比较表却没有、未获取 ID 堆在正文、标题跳级，以及修订是否破坏事实（marker/引用/数字/通道标签的 v1→v2 保护）；语义层由独立子代理判段落修辞过载/组织轴线切换/缺推理桥/摘要=正文压缩。产出 readability-audit.json 裁决；与事实审计并行，两闸都过才由 strip 出干净 review.md。Use when auditing a drafted literature/decision review for readability before finalizing, or gating a report on structure/coherence/density. 事实正确性 → review-auditor；篇章规划 → review-writer(plan)；组织论证 → literature-synthesis。
license: MITNC-1.0
---

# readability-auditor

> **路径约定（跨 agent）**：`${SKILL_DIR}` = 本 `SKILL.md` 所在目录；`${SKILLS_ROOT}` = 所有 skill 的公共安装根（即 `${SKILL_DIR}/..`）。已配置依赖根时优先用 `rs run <skill> <script>`；文中的 `uv run --no-project` 是零配置兜底。直接调用脚本时请把这两个占位符替换为实际绝对路径（或先 export），不要硬编码 `~/.claude`。

现系统能保证综述**正确**，但 `audit.py gate` 只审事实、**放行"正确但难读"**（1300 字超长段、一段十种修辞任务、摘要=正文压缩、两套组织轴线重复、引用墙、限定淹没主线）。本 skill 是与事实审计**并行**的第二道闸：只诊断、不改稿；判"读者能否高效理解主线、推理与层级"。

**为什么独立成 skill**（升级文档 §4.2）：事实审计与可读性审计**优化目标不同**——同一个 agent 兼判会"因重视完整性容忍信息墙、因追求简洁忽略限定、把正确误当清楚"。故各出 violation，由 writer 统一修订，冲突显式记录。子代理由主控另起、**不继承写作者思维链**（同 review-auditor 的独立性）。

## 输入契约：draft + text-plan + dossier

不是只看 draft——"是否有比较表""每节是否兑现 reader_question""未获取 ID 是否移附录"只有**对照计划与 dossier**才可判。所以是 **draft-vs-plan** 审计器：
- `<wd>/drafts/review-v1.md`（或 v2）— 被审草稿
- `<wd>/writing/text-plan.json` — 期望的节/段结构（review-writer 的 PLAN 产物）
- `<wd>/synthesis/review-dossier.json` — `comparison.cells`（须有表的硬触发）、`coverage_limitations`（未获取 ID）、`header.review_type`

## 两层

**确定性层（`readability.py`）**——密度指标（§10.2 metrics=alerts）+ 结构存在性 + 审计保护：
- 密度：段>600 必拆（high）/ >450 触审（medium）、句>150（medium）、段内括号>3、引用簇>4（citation-wall）。阈值常量见 [density-thresholds.md](references/density-thresholds.md)（与脚本两处一致，改一起改）。
- 结构：决策/SOTA 缺决策摘要（high）、`comparison.cells` 存在却无表（high）、text-plan 的节未成标题（medium）、标题跳级（low）、>8 个未获取 ID 堆在正文（high）。
- **审计保护（v1→v2 差分，`--baseline` 仅 v2 轮）**：修订不得改 `@claim(id,strength)` 标记集、不得丢引用、不得改数字、不得减通道标签——全 high。**必须在 strip 前跑**（strip 会删它要查的标记）。
- **信息去向审计（`--narrative-plan`，仅 selection_v1）**：按 marker 所在**区域**（摘要/正文/表格/附录/覆盖局限）判草稿是否兑现 narrative plan——audit_only/omit claim 泄漏进成稿、core main_narrative claim 正文缺失、摘要用了 summary_eligible=false claim、takeaway 未在摘要落地、须拆表却没拆（plan-not-realized）均 high；appendix claim 入正文、comparison claim 正文重述为 medium。缺 `--narrative-plan` 而 dossier 声明 selection_v1 → 自判 high fail-closed。

**语义层（独立子代理）**——见 [readability-subagent.md](references/readability-subagent.md)：判每段主修辞角色、是否多个互不从属主结论、主题句是否概括、相邻段是否有连接、读者是否须自补 warrant、是否重复论证、组织轴线是否中途切换、摘要是否只是正文压缩（§10.3）。产出 `<wd>/audit/readability-semantic-audit.json`。判据文档：[paragraph-roles.md](references/paragraph-roles.md)、[rhetorical-structure.md](references/rhetorical-structure.md)、[reader-expectation.md](references/reader-expectation.md)。

## Fast Track 编辑建议层（非闸，试验）

`protocol.writing_pipeline.readability_pipeline == "external_fastpath"` 时，Stage 7 在双审计之后、受约束修订之前，额外起两个**只读诊断角色**（Fast Track 试验，见 `docs/third-party-suggestions/20260806-research-skills-readability-next-step-plan.md` §4.1）：

| 角色 | 判读单位 | 输出 | 性质 |
| --- | --- | --- | --- |
| [global-logic-reviewer](references/global-logic-reviewer.md) | **跨节**逻辑链/转场/每节新增知识/冗余 | `writing/global-edit-plan.json`（≤5 全局 + per-section） | 编辑建议，**非闸** |
| prose-editor（兄弟 skill） | **句级**五道 pass 诊断 | `writing/prose-review.json`（≤20 句级） | 编辑建议，**非闸** |
| `readability.py surface`（确定性） | **strip 后** review.md 发布面 | `audit/surface-check.json`（黑名单/残留 marker/写作指引/标题跳级/宽表/摘要缺失） | strip 后最后一步 |

**与语义子代理的分工**：语义子代理管"**一段里**乱不乱"（段内修辞/轴切换），global-logic-reviewer 管"**节与节**连不连、每节是否新增知识"，prose-editor 管"**一句**顺不顺"，surface 管"**人类拿到**的是不是干净成品"。两个编辑角色的建议**不进** `combined-violations.json`、**不进** `revision-log` 必填项——writer 按 critical→important→minor 优先级选择性采纳；双闸（事实+可读性）与 strip 绑定不变。

## Narrative Selection v1（selection_v1：成稿前提纲闸 + 成稿后去向审计）

`dossier.writing_pipeline.narrative_planning == "selection_v1"` 时，readability-auditor 多担一个**成稿前**角色，并在成稿后多审一维：

| 角色/检查 | 何时 | 读什么 | 产物 | 闸 |
| --- | --- | --- | --- | --- |
| [semantic-outline-reviewer](references/semantic-outline-reviewer.md)（独立子代理） | **draft 前**（Stage 6.9） | 计划（narrative-plan/message-map/text-plan）+ dossier，**不读 draft** | `writing/semantic-outline-audit.json` | `plan.py outline-gate`（零 high 才 draft） |
| `readability.py gate --narrative-plan`（确定性） | **draft 后** | draft + narrative-plan + message-map | 并入 `readability-audit.json` | 去向未兑现即 high |
| readability 语义子代理（既有，扩展） | draft 后 | + narrative-plan | `readability-semantic-audit.json` | 计划偏离/知识增量未实现即 high |

**分工**：成稿前 `semantic-outline-reviewer` 审的是**计划本身能不能写**（主线唯一、每节有增量、摘要可回溯、比较拆分合理、没漏重要反证）——把结构不良的提纲挡在 draft 之前；成稿后 `readability.py --narrative-plan` + 语义子代理审的是**草稿是否兑现了计划**。前者**只读计划不读 draft**（此刻 draft 尚不存在），后者读 draft。二者都**不改文件、不判事实**。selection_v1 是 **fail-closed**：提纲闸不过就回 PLAN 改 narrative-plan、不静默降级。

## Conceptual Architecture v1（conceptual_v1：成稿前概念闸兼职 + 成稿后信号兑现审计）

`dossier.writing_pipeline.conceptual_architecture == "conceptual_v1"` 时（与 selection_v1 正交，可叠加），readability-auditor 再多担两项：

| 角色/检查 | 何时 | 读什么 | 产物 | 闸 |
| --- | --- | --- | --- | --- |
| [semantic-outline-reviewer](references/semantic-outline-reviewer.md) 的 Conceptual Coherence checks | **draft 前**（Stage 6.9，随提纲闸一并） | + `writing/conceptual-architecture.json` | 并入 `semantic-outline-audit.json` | 跨轴混淆/层级错配/假二分/轴静默切换即 high（挡 draft） |
| `readability.py gate --conceptual-architecture`（确定性） | **draft 后** | draft + conceptual-architecture | 并入 `readability-audit.json` | 信号未兑现即 high |
| [conceptual-reconstruction-probe](references/conceptual-reconstruction-probe.md)（仅 benchmark） | 成品后 | 成品 + reader_question，**不读架构** | `reconstructed-conceptual-map.json` | 非闸，只做回归对照 |

**成稿后确定性检查（§16.2）**：`--conceptual-architecture` 按 architecture 抽查草稿——`missing-reader-map`（进枚举前无地图句，medium）、`enumeration-under-signaled`（≥3 peer 却无 bold lead-in/bullet，medium）、`comparison-caveat-too-late`（排名表出现在不可比 caveat 之前，high）、`signal-not-realized`（signal_plan 承诺的小标题/表未出现，medium）。dossier 声明 conceptual_v1 而缺 `--conceptual-architecture` → 自判 high `conceptual-architecture-missing` fail-closed。**词义级正确性**（Hough 是否 extraction operator、ACOM 组合是否成立）不在确定性层，归 semantic-outline-reviewer 的 Conceptual Coherence checks。

## 硬闸（fail-closed）

```powershell
# 先起独立子代理产 readability-semantic-audit.json，再：
uv run --no-project python "${SKILLS_ROOT}/readability-auditor/scripts/readability.py" gate `
  --draft "<工作目录>/drafts/review-v1.md" `
  --text-plan "<工作目录>/writing/text-plan.json" `
  --dossier "<工作目录>/synthesis/review-dossier.json" `
  --subagent "<工作目录>/audit/readability-semantic-audit.json"
# v2 复审时加 --baseline "<工作目录>/drafts/review-v1.md" 开启审计保护
# selection_v1 加 --narrative-plan … --message-map …；conceptual_v1 加 --conceptual-architecture "<工作目录>/writing/conceptual-architecture.json"
```

**零 high-severity 才 `status=pass`**（密度 alert 是 medium/low、不单独拦停；拦停的是不含糊的结构破损、审计保护破损、以及语义层判 high 的过载/轴切换/缺桥）。产 `<wd>/audit/readability-audit.json`。

## 与事实审计的合流

主控把 `audit/audit.json`（事实）与 `audit/readability-audit.json`（可读性）交 `plan.py combine` 合成 `writing/combined-violations.json`（id 命名空间化）→ writer 受约束修订。**两闸都 pass** 才由 `audit.py strip --readability <本文件>` 出干净 `review.md`——不过任一闸就没有干净成品。
