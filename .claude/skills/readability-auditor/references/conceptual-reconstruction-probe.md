# 概念重建探针（Conceptual Reconstruction Probe）— 方法

> 对应 plan doc `docs/third-party-suggestions/20260810-research-skills-next-stage-conceptual-architecture-rhetorical-signaling-plan.md` §30/§31。**这是 benchmark 评测协议，不是流水线闸**，不进 lit-review 编排、不 fail-closed。用来验证 `conceptual_v1` 是否真的让冷读者一次通读后能重建作者脑中的方法地图。

## 为什么需要它

conceptual.py / 语义 outline reviewer / readability `--conceptual-architecture` 只能验证**计划与草稿在结构上自洽**（每类有 claim、每路线是 observable×mechanism、reader-map 已兑现）。它们无法验证**冷读者是否真的重建出这张地图**——那是主观的、只能靠人读。本探针把这条主观标准变成可对照的判分。

## 协议（fixture-agnostic）

1. **读者**：未参与该报告写作、具备一般领域背景但不熟悉该报告具体文献的人。
2. **材料**：只给待测成品 `review.md`。**不给** `expected-conceptual-architecture.json`、`text-plan.json`、plan、dossier。
3. **通读一次**，不回看。读者用自己的话重建方法地图：有哪几条**轴**、每轴分几**类**、各**方法路线**如何在轴上定位、哪些是**使能项/采集**而非独立推断路线。
4. **回答 archetype 问题**（下节），逐题判 `full / partial / miss`。
5. **planned vs reconstructed 对照**：把读者重建的轴/类与 `expected-conceptual-architecture.json` 的 `axes[].concept_level` + `categories` + `routes` 逐项比对。

## Archetype 问题（据 architecture 生成具体版）

对任一 conceptual_v1 报告，从其 `expected-conceptual-architecture.json` 生成这 6 类问题的具体实例：

| # | archetype | 从架构取 | full 判据 |
|---|---|---|---|
| Q1 | 主 observable 轴有哪几类？ | `axes[concept_level=physical_observable].categories` | 列全该轴所有 category label |
| Q2 | 主 inference mechanism 有哪几类？ | `axes[concept_level=inference_mechanism].categories` | 至少区分该轴各 category |
| Q3 | 某跨轴方法为何"既用 X 又用 Y"？ | 一条 `route`（其 observable 与 mechanism 分属两轴） | 说清 X=observable/representation、Y=inference mechanism，是**两轴**非同轴 |
| Q4 | 某使能项/采集项在框架里属于哪里？ | `route.enablers` / `acquisition_modalities` | 答"采集/使能项"，**不**与推断路线同层 |
| Q5 | "打分/中间量"为何不必与"反演"互斥？ | 一个既作中间量又可作 output 的 mechanism category | 说清同一操作在不同 task 下角色不同 |
| Q6 | 精度数字能组成统一 leaderboard 吗？ | comparison `pre_caveat` / `quantity_scale` | 答"不能"，只能比同 scale，因 modality/task/output/error 定义不同 |

> 具体 fixture 的**答案键**随 fixture 走（见对应 benchmark 目录，如 `benchmarks/readability/conceptual-architecture-v1/ued-misorientation/` 的探针实例）。本文件只定义如何**从任意 architecture 生成问题并判分**。

## 记分表（每组各填一次）

```
reader_id / group           # A=selection_v1 基线；B=+conceptual_v1
Q1..Q6: full|partial|miss
matched_axes:        n / 轴总数        （每条 concept-level 轴是否被重建）
matched_categories:  n / category 总数
cross_axis_confusions: n              （把 observable 当 mechanism 等，对应语义 S1/S3/S5）
can_draw_method_map: yes|partial|no   （§31 关键问题："我能否画出作者脑中的方法地图"）
```

## A/B 归因纪律（§27 WP9）

B 组相对 A 组的预期改善：Q1/Q2 partial→full、Q3–Q5 跨轴混淆下降、Q6 命中不可比 caveat、`can_draw_method_map` 提升。**归因前提**：B 组只加 conceptual_v1，**不得**同时引入 section packets / compression / adaptive scaffolding，否则改善无法归因于概念架构本身。与 `human-rubric.md`（主观 1–5 分）互补——rubric 测感受，本探针测客观可重建性。
