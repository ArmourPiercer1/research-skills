# UED 误倾反演成品 — 人工评分 rubric（Conceptual Architecture v1）

> 用于对同一 UED 调研任务的两版成品（A = selection_v1；B = selection_v1 + conceptual_v1）做人工 A/B。
> 不要求统计显著性；关键是一个问题：**读完后我能否画出作者脑中的方法地图，且与 planner 的 architecture 基本一致？**

## 六维打分（每维 1–5）

| 维度 | 1 分 | 3 分 | 5 分 |
|---|---|---|---|
| classification clarity（分类清晰度） | 方法像一锅乱炖，说不清按什么分 | 能看出大致分组，但边界模糊 | 明确"先按 observable、再按 inference"两轴 |
| axis stability（分类轴稳定性） | 一段内混用"依据什么信号/怎样反演/怎样采集" | 大体单轴，偶有滑轴 | 每个 peer 列表成员回答同一个问题 |
| method composition clarity（路线组合清晰度） | ACOM 被写成"几何法 vs 模板法"的假二选一 | 提到组合但不成体系 | 每条 route 写成 observable × mechanism（+输出/采集/边界） |
| comparison validity（比较有效性） | 先立"高/低精度档"再撤销 | 有 caveat 但滞后 | 排名前先声明不可比、只作数量级参照 |
| paragraph logical focus（段落逻辑聚焦） | acquisition/extraction/inference/output 同段并列 | 偶有跨层 | 一段一个一级分类动作，换层即换段/转场 |
| visual navigability（视觉可导航性） | 有语义结构却是一整块 prose | 部分加粗但无体系 | 三项以上 peer 用 bold/bullet/subheading 显性化，且粗体不滥用 |

## 五题冷读者任务测试（读完成品后闭卷回答，对照 §30）

1. 文中三类主要 physical observable 是什么？（期望：带/菊池几何、积分强度、圆盘内部强度结构）
2. 主要 inference mechanism 有哪几种？（期望：显式几何 / 模板匹配 / 正演·全图样配准 / 对称·打分）
3. ACOM 为什么既"用几何"又"用模板匹配"？（期望：几何=observable/representation，模板匹配=inference mechanism）
4. PED 在框架里属于哪一层？（期望：acquisition/enabler，非与 matching/registration 同层的 route）
5. 精度数字能否组成统一 leaderboard？（期望：不能，只能比数量级，因模态/任务/误差定义不同）

## 成功判据

- B 版在 classification clarity / method composition clarity / comparison validity 三维显著高于 A 版；
- 冷读者五题正确率 B > A，尤其 Q3（ACOM 组合）与 Q4（PED 层级）；
- 冷读者重建的方法地图与 `expected-conceptual-architecture.json` 的 axes/routes 基本一致（reconstruction probe 亦然）；
- factual / readability / surface 三闸均无退化。

> 注意（§32/§35）：本阶段不以"更短"为 KPI。修订后段落可能字符数持平甚至略增；只要从"混层长段"变为"三类 observable + 四种 inference route + 明确 crosswalk"，即为改善。
