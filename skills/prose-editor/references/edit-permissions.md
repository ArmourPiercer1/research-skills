# edit-permissions — 允许/禁止编辑矩阵

Fast Track 编辑建议层的**权限边界**（计划文档 §3.4 的 Prose editor 安全合同改写为仓库合同）。prose-editor 只产建议；本表约束的是 **review-writer 的 REVISE 子代理**在采纳建议时能做什么、不能做什么。`plan.py revlog` 与 `readability.py scan_protection`（v1→v2 差分）是机器兜底。

## 允许

| 操作 | 说明 |
| --- | --- |
| 拆句 / 合句 | 一句一个主 claim；合句仅当两句确属同一主张 |
| 改写转场 | 补节间/段间桥，不引入新论断 |
| 删无信息元话语 | "值得注意的是/本节将讨论" 类 |
| 主动语态化 | 指出施动者（该文献/该工作/我们） |
| 减少标点密度 | slash、箭头、破折号、括号的堆叠（括号限定提为独立句） |
| 统一术语 | 按 `dossier.terminology` 对齐，不换同义表达 |
| 长 bullet → 短段落/小表 | 结构简化，内容不变 |

## 禁止

| 操作 | 后果 |
| --- | --- |
| 新增事实 / 新增引用 | 越界——`audit.py gate` 孤儿/无据引用会拦 |
| 删除限定 | 越界——限定是 claim 边界的一部分 |
| 改数字 | 越界——`scan_protection` number-changed 拦 |
| 改 claim strength | 越界——`scan_protection` marker-set-changed / revlog strength_preserved 拦 |
| 自行重新解释 evidence | 越界——事实归 review-auditor |
| 迁移证据 → 直接证据 | 越界——事实归 review-auditor |
| 删除核心 boundary | 越界——boundary 是 claim 的一部分 |
| 动章节顺序 / 加删章节 | 归 global-logic-reviewer 建议，writer 评估后也须过双闸 |

## 边界情形

- **摘要措辞重写**（摘要后置）：允许换措辞、压缩、改句序，**保持每条 takeaway 的 claim 绑定不变**（marker 集不变）——`scan_protection` 的 marker-set-changed 会拦"增删摘要结论"。
- **编辑建议与双闸冲突**：先满足双闸（hard），编辑建议在双闸通过后作为 optional 采纳；冲突时放弃建议，不绕过闸。
