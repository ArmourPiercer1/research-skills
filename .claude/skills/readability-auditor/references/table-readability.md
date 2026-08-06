# 表格可读性（wide-table 规则）

> Fast Track（计划文档 §4.1 规则 3：十列表格拆为 ≤6 列，或"简表 + 详细附录"）。常量同时写死在 `scripts/readability.py`（`TABLE_MAX_COLS`/`FIXED_TABLE_COLS`）——改一处必改另一处。

## 判定规则

- **表宽上限 6 列**（`TABLE_MAX_COLS`）。
- **模板契约列数** = 固定 3 列（`直接性 / 主要边界 / 本项目角色`，`FIXED_TABLE_COLS`）+ 判据列（`dossier.comparison.criteria` 长度）。SOTA 模板 §2 的比较矩阵就是这种结构。
- **触发条件**：仅当 `dossier.comparison.cells` 存在（`_has_cells`）——即"须有表"的硬触发（与 `missing-comparison-table` 镜像）。`cells` 不存在就不该出表，也不该判表宽。
- **严重度 medium（alert）**：表宽是结构可读性问题，不是事实问题；strip 后修复代价高，故 surface 里也只提醒。

## 判定算法（`readability.py scan_table_width`）

1. 解析 markdown 表（`_parse_tables`）：转义感知竖线切分（`\|` 不切）、跳过分隔行、按表块（表头+数据行）记录 `n_cols`。
2. `n_cols > 6` → `wide-table` violation（medium）。
3. 提示定位：若 `3 + len(criteria) ≤ 6` 但实际列数超出，附加"超出模板契约列数"提示——区分"判据太多没拆表"与"writer 擅自加列"。

## 拆表动作契约（REVISE 子代理执行，脚本不写正文）

- `dossier.comparison.criteria` > 3（总列 >6）时：**主文 §2 只留与读者决策最相关的 3 个判据做简表**（按 message-map takeaway 相关性排序），完整 `cells`（含 value + claim_id 绑定，人类版不显示 claim_id）全部移**附录 B 详细证据矩阵**。
- 正文不写第二遍横向对比散文（模板 §2 既有约束）——拆表后仍是"表承担比较"。

## 与语义子代理的分工

确定性层只判"列数超限"；"这张表是否该存在、列是否都在正文被讨论"由 readability 语义子代理据 [rhetorical-structure.md](rhetorical-structure.md) 判（D2 cross-reference：每张表须被正文引用与讨论）。
