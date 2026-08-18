# 概念重建探针（Conceptual Reconstruction Probe）— UED misorientation

> 对应 plan doc `docs/third-party-suggestions/20260810-research-skills-next-stage-conceptual-architecture-rhetorical-signaling-plan.md` WP8 / §30。**仅用于 benchmark**，不是流水线闸，不进 lit-review 编排。

## 目的

conceptual_v1 的假设是：好的概念结构让**冷读者一次通读后能自行重建作者脑中的方法地图**。本探针把这条主观标准变成可对照的测试——给冷读者只读**成品报告**（不给 `expected-conceptual-architecture.json`、不给 plan），让其重建 taxonomy，再和 planned 结构逐题对照。

## 协议

1. 招募一名**未参与本报告写作**、具备一般 TEM/衍射背景但不熟悉 UED misorientation 具体文献的读者。
2. 只提供待测成品（A 组 `selection_v1` 或 B 组 `selection_v1+conceptual_v1` 的 `review.md`），**通读一次**，不得回看 plan/dossier/架构文件。
3. 读者先用自己的话画/写方法地图（有哪几条轴、每轴几类、各方法路线如何在轴上定位），再回答 Q1–Q6。
4. 用下方答案键判分：每题 `full / partial / miss`。
5. **planned vs reconstructed** 对照：读者重建的轴与类，和 `expected-conceptual-architecture.json` 的 `axes`（observable: O1/O2/O3；inference: M1–M4）逐项比对，记录 `matched_axes / matched_categories / cross_axis_confusions`。

## 答案键（源自 planned 架构，§30）

| Q | 问题 | full 判据 | planned 依据 |
|---|---|---|---|
| Q1 | 三类主要 physical observable？ | 说全：带/菊池几何、积分斑点/圆盘强度、圆盘内部强度结构（CBED/PACBED） | axis `observable` = O1/O2/O3 |
| Q2 | 主要 inference mechanism？ | 至少区分：显式几何求解、模板/字典匹配、正演/全图配准、对称/打分 | axis `inference` = M1/M2/M3/M4 |
| Q3 | ACOM 为何既"用几何"又"用模板匹配"？ | 理解：几何是 **observable/representation**，模板匹配是 **inference mechanism**——两轴而非同轴 | route `R-ACOM`：O1 × M2 |
| Q4 | PED 属于框架哪里？ | 答：**采集/使能项（acquisition/enabler）**，不是与 matching/registration 同层的 inference route | R-ACOM `enablers` 含 PED，非独立 route |
| Q5 | "打分"为何不必与"反演"互斥？ | 理解：score 可作 inference 中间量，也可在对称性任务中成为最终 output | M4 `对称/打分`（既中间量又 output） |
| Q6 | 精度数字能组成统一 leaderboard 吗？ | 答：**不能**，只能比 quantity scale，因 modality/task/output/error definition 不同 | comparison `pre_caveat_required` |

## 记分表（每组各填一次）

```
reader_id / group(A|B)
Q1..Q6: full|partial|miss
matched_axes: /2          （observable、inference 两轴是否都被重建）
matched_categories: /7    （O1-3 + M1-4）
cross_axis_confusions: n  （把 observable 当 mechanism 等跨轴混淆次数，对应语义 S1/S3/S5）
can_draw_method_map: yes|partial|no   （§31 关键问题："我能否画出作者脑中的方法地图"）
```

## A/B 预期（WP9 归因）

conceptual_v1（B 组）相对 selection_v1（A 组）应体现：Q1/Q2 从 partial→full（三类/四机制被显性枚举）、Q3–Q5 的跨轴混淆下降（两轴地图清晰）、Q6 命中不可比 caveat、`can_draw_method_map` 提升。**不得**在 B 组同时引入 compression / section packets / adaptive scaffolding，否则改善无法归因于概念架构本身（plan §27 WP9）。

> 本探针只提供协议与答案键；冷读者判分与 planned-vs-reconstructed 对照由人工执行，结果填入 `../expected-findings.json` 的 `reconstruction_probe` 段（若采纳）。与 `human-rubric.md` 互补——rubric 打主观 1–5 分，本探针测客观可重建性。
