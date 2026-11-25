# 段落修辞角色（paragraph roles）

> 判据来源：升级文档 §5.4、§6.4。text-plan 里每段声明一个 primary `role`；本 skill 语义层判**正文实际承担的角色**是否与声明一致、是否一段多担。角色枚举与 `review-writer/schemas/text-plan.schema.json` 一致。

## 角色枚举

| role | 含义 |
| --- | --- |
| `orientation` | 定位/铺垫：本节回答什么问题、读者需先知道什么 |
| `main_claim` | 主结论：本段的中心论断（nucleus） |
| `evidence` | 证据：支撑主结论的关键证据 |
| `comparison` | 比较：同口径下的横向对比（通常指向比较表） |
| `mechanism_or_warrant` | 机制/推理桥：为什么证据能支撑该结论（Toulmin warrant） |
| `counterevidence` | 反证：相反结果或反例 |
| `boundary` | 边界：适用范围、失效条件、迁移限制 |
| `project_implication` | 项目含义：对本项目意味着什么（工程推断/建议） |
| `transition` | 过渡：无新事实的导航句 |
| `section_takeaway` | 小节结论：本节一句话收束 |

## 硬规则

- **一段一个 primary role**，至多一个 secondary role。
- **一段不得同时包含 ≥3 个方法族**，也不得包含 ≥2 个互不从属的主结论（nucleus）——命中即 `paragraph-overload`（high），要求拆段。
- `project_implication` **不得**与新的领域事实混在同一句——项目建议与领域综述分开。
- `boundary` 应位于相关结论**之后**，而不是散落在多个括号里。
- 每节推荐固定四步：**takeaway → evidence → boundary → implication**（§6.3），避免边写证据边临时生成项目建议。

## 典型过载信号（判 `paragraph-overload`）

一段里读者被迫连续切换 `主要结论 → 支持证据 → 算法变体 → 安全条件 → 局部替代 → 反例 → 项目建议`——这不是"段落长"的表面问题，而是**一段没有单一中心修辞功能**。按 main_claim / enhancements(evidence) / alternatives(counterevidence) / boundary / project_implication 拆成多段。
