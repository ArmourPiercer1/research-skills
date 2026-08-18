# discourse-relations — 概念关系的写作合同（Conceptual Architecture v1）

> writer 在复杂节落笔的**关系表达合同**（plan doc 20260810 §8/§15）。它把 `conceptual-architecture.json` 的 `discourse_commitments[]` 翻译成 prose 规则：什么时候能写"分为/相对/另一类/共同/相比/因此"，两端必须满足什么。**关系词不是修辞填充，是在 prose 中声明逻辑关系**——写错就是概念错误。

## 复杂节的写作顺序（§15.1）

taxonomy-first / two_axis_matrix 节的逻辑顺序（不必逐项独立成小节，但**顺序不能逆**）：

```
1. reader map（一句地图句：先按什么轴，再按什么轴）
2. axis 1 categories（peer，显性化）
3. axis 2 categories（peer）
4. crosswalk routes（每条 route 按统一顺序）
5. outputs
6. comparison / boundary
7. synthesis
```

### Route 写作模板（§15.2）

每条 route 内部按统一顺序回答（最终 prose 不必显示这些 label，但内部必须齐全）：

```
observable：它利用什么信息？
representation/extraction：如何把信号变成可计算量？
inference：怎样求状态？
output：最终输出什么？
acquisition / enabling conditions：需要什么数据条件？
boundary：哪里会失效？
```

这样写，"ACOM 是几何法还是模板法"这种假二选一自然消失——它在 observable 层用斑点几何、在 inference 层用模板匹配。

## 关系词铁律（对应 discourse_commitments，也是 prose-editor 第六道 pass 的判据）

| 关系词 | 必须满足 | 写错的后果 |
| --- | --- | --- |
| **分为 / 归为** | 对应一个 explicit taxonomy（真有 axis + peer categories） | 无 axis 却"分为"= 假分类 |
| **相对 / 另一类 / 相反 / 两支** | 两端是 **same-axis peer**（`contrast.same_axis=true` 且确在同一 axis） | 跨层"相对"= false-dichotomy / axis-conflation |
| **共同 / 都 / 均** | property 适用于集合**所有**成员（`shared_property.support="all"` 属实） | 把 route-specific 约束写成共性 = scope-overgeneralization |
| **相比** | 有明确 comparison basis；若 `pre_caveat_required` 则 **caveat 在排名前** | 先排名后 caveat = comparison-caveat-too-late |
| **因此 / 从而** | 有 warrant / 因果或推断桥 | 无桥"因此"= 逻辑跳步 |

### 组合关系不写成互斥（§8.3/§15.3）

当 `conceptual-architecture` 记的是 `composition`（component_a × component_b → route）时，写：

- ✅ "ACOM 在 observable 层利用斑点几何，在 inference 层采用模板匹配。"
- ❌ "几何法与模板法……"（把一个 route 的两个层级写成两条竞争路线）

**禁止 shortcut**："另一类是……"只有当 conceptual architecture 明确 `same_axis=true` 时才允许（§15.3）。

## 比较的顺序（§8.4）

若某 comparison 的 `pre_caveat_required=true`：**先写 caveat（模态/任务/误差定义不同、只作数量级参照），再写"高/低精度档"**。读者不应先建立错误 leaderboard 再被撤销。

## 非同层对象不并列

`concept_levels[]` 台账里的对象（extraction_operator / optimizer / acquisition / output / metric）**不得**与 inference routes 并列枚举。Hough 是提取算子（写在 route 的 representation/extraction 环节），PED 是采集使能条件（写在 acquisition 环节），Gauss–Newton 是 route 内部优化器，orientation 是 output——它们各归其位，不进"方法谱系"的 peer 列表。

## 边界

这些规则约束**关系表达**，不改事实：不新增 claim、不改数字/strength、不删限定、不动引用。严重的本体错误（如把 output 写成与 inversion 互斥）由语义提纲闸 / 成稿后 readability 语义子代理判 high；句级关系词提示由 prose-editor relation-wording pass 给（advisory）。
