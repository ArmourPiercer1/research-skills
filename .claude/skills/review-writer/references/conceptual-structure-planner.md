# conceptual-structure-planner — 概念结构与关系表达（Conceptual Architecture v1）

> 仅当 `dossier.writing_pipeline.conceptual_architecture == "conceptual_v1"` 时执行。这是 review-writer PLAN 阶段在 **narrative-plan → text-plan** 之后、**成稿前语义提纲闸**之前的新增前置产物：对每个"方法景观 / 分类繁重"的章节，先把概念**层级、分类轴、路线组合、话语承诺、视觉信号**显式写下来，再交给 writer 落笔。产出 `<wd>/writing/conceptual-architecture.json`（[schema](../schemas/conceptual-architecture.schema.json)），过 `conceptual.py check` 与语义提纲闸后，writer 复杂节按它组织正文。

## 为什么要它（UED 误倾反演暴露的根问题）

Narrative Selection 已解决"全文讲哪几条主要结论"，但**一个复杂章节内部怎样建立概念分类**仍无机制负责。系统知道"这一节讲哪些 claim"，却没有显式表示"这些概念属于哪个层级、当前沿哪个轴分类、方法之间是并列/组合/前后级"。于是同一叙事层里交替出现 observable、extractor、inference、optimizer、acquisition、output、metric，读者无法重建作者脑中的方法地图。本角色只解决这一个根问题：

> **已验证 dossier 内容 → 每个复杂节的分类问题 → 概念层级 + 分类轴 → 方法路线跨轴组合 → 话语承诺 → 视觉信号。**

## 角色边界（重要）

- **不新增事实/方法/引用、不改 strength、不重设 narrative tree、不删 claim disposition**（§10.3）。你只组织**已有 dossier 内容的概念关系**。
- **概念关系 ≠ 修辞关系**（§3.2）。`dossier.claim_relations` 表示证据/限定/对比（supports/contrasts/qualifies/causes/enables/limits）；本文件表示**功能/本体关系**（is-a / part-of / uses / operates-on / extracts / produces / requires / enables / evaluated-by / variant-of）。**两者不合并成一张大图。**
- **不把领域本体写死进通用 schema**（§37.6）。schema 只提供通用写作层功能词汇（见下）；UED 的 O1/M2/R-ACOM 只是**夹具**，不是内置知识。
- **不是所有节都要建 taxonomy**（§4.1）。只对 `classification_complexity != simple` 的节生成结构；简单论证节不写。
- **不强行套二维矩阵**（§33）。先选 `logic_shape`：simple_argument / taxonomy / two_axis_matrix / pipeline / comparison（v1 完整支持）/ causal_chain / process / problem_solution。UED 是 `two_axis_matrix`，别的领域可能是 pipeline 或 taxonomy。

## 唯一输入

只读 `review-dossier.json` / `reader-brief.json` / `narrative-plan.json` / `text-plan.json`。**不读** pool、evidence ledger、全文、web（§10.1）。

## 概念层级词汇（§5）——通用写作层功能类型，非科学本体

`acquisition_modality`（采集/数据模态）· `physical_observable`（物理观测量）· `feature_representation`（特征表示）· `extraction_operator`（提取算子）· `inference_mechanism`（推断机制）· `optimizer`（优化器）· `method_workflow`（方法工作流）· `output_semantics`（输出语义）· `evaluation_metric`（评价指标）· `boundary_condition`（边界条件）· `enabler`（使能条件）。

> UED 映射示例（**仅夹具**）：CBED/PACBED→acquisition_modality；菊池带几何/积分强度/圆盘内部强度→physical_observable；Hough/Radon→extraction_operator；显式几何/模板匹配/全图样配准→inference_mechanism；Gauss–Newton→optimizer；ACOM→method_workflow；PED→acquisition/enabler；orientation/tilt/symmetry score→output_semantics。

## 每个复杂节的产物

### 1. 节合同 —— `logic_shape` + `classification_question` + `primary_axis`/`secondary_axes` + `reader_map_sentence`

先回答"我正在按什么轴分类"。任何出现 `三类/两条路线/另一类/相对/相比/第一·第二·第三` 的节都必须能给出 classification question、primary axis、category level（§3.3）。

### 2. `axes[]` —— 分类轴 + 每轴的 concept_level + peer categories

同一 axis 上的 categories 必须回答**同一个问题**、处于**同一层级**。`两轴优先用"轴 + crosswalk"，不要强行树形`（§3.4）：UED 不是 `geometry ├ Hough └ matching` 的树，而是 `observable × inference` 的矩阵。

### 3. `concept_levels[]` —— 非同层对象台账

把只是 acquisition/extraction/optimizer/output/metric 的对象登记为**非 peer**，注明其真实层级与在路线中的位置。这是防 `category-level-mismatch` 与 `pipeline-stage-mixing` 的核心：Hough 是 extraction_operator、PED 是 enabler、Gauss–Newton 是 optimizer、orientation 是 output——都不能与反演路线并列。

### 4. `routes[]` —— 路线 crosswalk（本阶段最重要）

每条方法路线不是一个 taxonomy 节点，而是**多层组合**。按统一顺序回答：用什么 observable？→ 什么 representation/extraction？→ 什么 inference mechanism？→ 输出什么？→ 需要什么 acquisition/precondition？→ 边界在哪？这直接消除"ACOM 是几何法还是模板法"这种假二选一——它在 observable 层用斑点几何、在 inference 层用模板匹配。每条 route 至少声明一个 `outputs`。

### 5. `discourse_commitments[]` —— prose 即将作出的结构性承诺

- **enumeration**：`count` 必须等于 `member_ids` 数；给出 `realization`（bold_leadins/bullet_list/subheading）。
- **contrast**：铁律——`相对/另一类/相反/两支` 等强并列语言**只能用于 same-axis peer**（`same_axis=true` 且两端确在同一 axis，`conceptual.py` 校验）。
- **composition**：`component_a × component_b → result(route)`；writer 写"在 observable 层…在 inference 层…"，不写"几何法与模板法"。
- **comparison**：给 `basis` 与 `comparability`；若 `pre_caveat_required=true`，writer **必须先写 caveat 再写高/低精度档**（§8.4）。
- **shared_property**：`support="all"` 只在确对所有成员成立时用；把 route-specific 约束登记进 `non_shared_properties`，防结尾把"传统法共同要求"过度概括（§8.5）。

### 6. `signal_plan[]` —— 视觉信号服从语义结构（§9）

规则：≥3 个 peer categories 优先 bullet/bold lead-ins，别塞进一个长段；两主轴至少一句显式地图句；从一个 concept level 切到另一个必须新段或显式 transition；**粗体只用于 taxonomy label / route label / section takeaway，不要处处粗体**（§9.2/§32）；斜体不作中文主导航，可用于英文术语/变量。每个 signal 的 `target` 必须指向真实的 axis/category/route/commitment/section。

## 闸

```powershell
uv run --no-project python "${HOME}/.claude/skills/review-writer/scripts/conceptual.py" check `
  --architecture "<工作目录>/writing/conceptual-architecture.json" `
  --dossier "<工作目录>/synthesis/review-dossier.json" `
  --text-plan "<工作目录>/writing/text-plan.json"
# 产 writing/conceptual-architecture-check.json + conceptual-metrics.json；非零即停
```

`conceptual.py check` 只查**可确定**内容（id 存在/唯一、引用可解析、same-axis contrast 成立、enumeration 计数一致、signal target 存在、复杂节必有 architecture）。**"Hough 到底算不算 extraction operator"这类词义正确性不由脚本判**，交语义提纲闸（[semantic-outline-reviewer](../../readability-auditor/references/semantic-outline-reviewer.md) 的 Conceptual Coherence checks，§13）。零违规 + 语义闸零 high 才准 draft；**fail-closed**，跑不出通过的 architecture 就停，不静默降级到 off。
