# structural-signaling — 视觉信号风格合同（Conceptual Architecture v1）

> Fast Track / `conceptual_v1` 下 writer 的**视觉 signaling 约束**（plan doc 20260810 §19）。核心原则一句话：**semantic structure first, formatting second**——视觉信号只在**已有正确 conceptual architecture** 时才有意义（§32）。粗体不是逻辑：`bold != logic`。正确顺序是 `ontology → classification axes → discourse order → signaling → sentence polish`；错误顺序是"长段 → 加粗几个词 → 看起来像结构化"。

## 强制原则

### 分类标签：≥3 项 peer categories 必须显性化

一个 axis 上有 **3 个或更多** peer categories 时，**必须**通过 `bold lead-in` / `bullet` / `subheading` 至少一种显性化，不要塞进一个长段。

- ✅ `**菊池带几何** —— …` `**斑点/圆盘积分强度** —— …` `**圆盘内部强度结构** —— …`
- ❌ "可以从三组物理特征入手：菊池带几何、斑点积分强度以及圆盘内部结构……"（三类沉在一句里，读者要自己数）

对应 `conceptual-architecture.json` 的 `signal_plan[]`：若某 enumeration 的 `realization == bold_leadins`，则每个 member category 的 label 必须以 `**label**` 出现在该节（`readability.py --conceptual-architecture` 会确定性抽查，缺失记 medium `enumeration-under-signaled`）。

### 一个段落最多一个一级分类动作

不要把 `第一…第二…第三…但另一类…另一方面…` 全塞在同一段。换 concept level（如从 inference mechanism 切到 acquisition）就**新起一段或给显式 transition**。

### 粗体数量：只强调三类对象

粗体只用于 **taxonomy labels / route labels / section-level takeaway**。避免术语处处粗体——满屏粗体等于没有重点，也会让 readability surface 检查更难判断真正的结构。

### 斜体：默认不作主结构信号

中文正文的导航层不用斜体。斜体可用于英文术语、变量名、特殊引用语。

### 表格：多路线 × 多属性才用

表格适用于 **多 route × 多 criteria** 的横向比较，不是把"讲机制的长句"搬进表格。表格仍受 ≤6 列（`TABLE_MAX_COLS`）约束：主表留 top 判据简表，完整矩阵进附录 B（与 narrative-plan 的 `comparison_strategy` 一致）。

## 与其他层的关系

- **服从 conceptual architecture**：signaling 只把 `axes/categories/routes/commitments` 已确定的结构显性化，不新造结构。
- **不改事实**：加粗/分点/建表都不得改动 claim marker、引用、数字、strength——与 [edit-permissions](../../prose-editor/references/edit-permissions.md) 一致。
- **成稿后审计**：`readability.py --conceptual-architecture` 抽查 signal_plan 是否兑现；`surface` 检查粗体是否泛滥/表是否过宽；prose-editor 第六道 relation-wording pass 查关系词是否与 same-axis/comparison basis 匹配。
