# scope 审计规则（范围过泛）

综述最常见的越界是**把有条件的结论说成无条件、把局部说成全局**。§15 的原样例子：把"单步 poll 方向数与维数解耦"写成"算法整体维数稳健"；把某 benchmark 上的结果写成"对所有问题"。

## 确定性层能做的（`audit.py`）
只能抓一个**粗信号**：句子里出现**全称词**（所有/一切/任意/全部/普遍/任何/总是/无论/all/every/always/general），而句尾标记的 claim **带非空 `scope`**（即该 claim 本身是条件性的）→ 报 `overgeneralization`（medium）。这是保守网：只在承证句上触发，避免误伤普通行文。

## 语义层要判的（审计子代理）
确定性抓不到"没有全称词但仍越界"的情形，靠子代理对照 dossier 的 `scope` 判：

1. **条件 → 无条件**：证据成立于 `setting`/`assumptions` 某组条件，句子却省略条件、作普适陈述。
2. **局部量 → 整体量**：把"单步/单指标/某分量"的结论提升为"整体/总体/全流程"（复杂度、稳健性、效率尤其高发）。
3. **单 benchmark → 所有问题**：一个数据集/任务上的结果推广到问题类全体。
4. **可实现性 → 性能优势**：把"接口能适配/能跑通"写成"会更快/更好"（§15 的 ManifoldDFO 例）。
5. **局部结论 → 全局结论**：某子群/某设定的发现说成领域普遍规律。

判定越界时给 `type:"overgeneralization"` 或 `type:"scope-inflation"`，`severity` 视其是否触及核心推荐：触及推荐结论 → high；否则 medium。`required_action` 给"补回适用范围限定"或"降级为条件性表述"。

## 与 review_type 的关系
`scoping_review`/`systematic_mapping` 描述版图，本就不该给方案排名；`decision_review` 给推荐但**不得**自称"完整覆盖领域"除非检索协议达标。这些越界由 genre 检查兜（协议 `claim_scope.disallowed` 明列，审计对照）。
