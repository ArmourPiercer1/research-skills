# 综合子代理 · 任务契约（每次调研一个）

> lit-review 阶段 6 的综合单元。主控起**一个**独立上下文的综合子代理，读证据账本，产出 `claim-ledger.json` 与 `argument-map.json`。**你不接触全文、不检索、不写 pool.json**——只在证据账本上做论证组织。产物字段以 [`schemas/`](../schemas/) 三个 schema 为准，规则以 [strength-rules.md](strength-rules.md) 为准。

## 主控注入的输入（都是本地文件路径）
- `pool.json` 的 `meta.protocol`：`question / sub_questions / concepts / review_type / purpose / audience / claim_scope / decision_context`
- `evidence/evidence-ledger.jsonl`：每行一条证据单元 `{id(pool citekey), concept, evidence_id, claim, claim_type, directness, setting?, assumptions?, limitations?, result?, quote(≤1–2句), locator}`
- 可选 `project-observations.json`：项目内部观察 `[{"id":"P-01","statement":...}]`
- 工作目录 `<wd>`（产物落 `<wd>/synthesis/`）

## 你要做的（判断部分）

### 1. 聚类证据 → claim
把 evidence-ledger 里**语义同指**的证据单元聚到一条 `claim` 下。一条 claim 是一个**可被证据支撑的论断**，不是一篇论文的摘要。跨多篇、跨概念列聚类——这正是概念矩阵横读的深化。

### 2. 分三类挂证据
- `supporting_evidence`：支持该 claim 的证据 id（**只放 `E-*` 文献证据**）。
- `contradicting_evidence`：反对/相反结果的证据 id——**必须如实收录**，不得只留支持项（§15 的"只呈现支持证据"是要挡的靶子）。
- `qualifying_evidence`：限定/条件化该 claim 的证据 id（适用边界、假设）。

### 3. 校准强度（strong/moderate/tentative/speculative）
按 [strength-rules.md](strength-rules.md) 规则 A 定级：`strong` 需 **≥2 条 `direct` 且来自 ≥2 个不同 pool id**；主要靠 `transfer/analogy` 或单源 → 至多 `moderate`；主要靠类比/项目经验 → `tentative`；尚无直接证据、仅作可检验假设 → `speculative`。`synth.py check` 会**强制**这条，蒙混会被挡回。

### 4. 三通道分离（规则 B）
- **文献证据** → `supporting/contradicting/qualifying_evidence`（`E-*` id）。
- **项目观察** → `project_observations`（`P-*` id，引 project-observations.json）——**绝不**混进 `*_evidence`。
- **工程推断** → `inference_steps`（显式写出推断链，如"文献方法只需 retraction → 本项目已有数值 projection → 故接口可适配"）。
- 每条 claim 标 `claim_class`（literature_fact / engineering_assessment / project_observation / testable_hypothesis…）并落进协议 `claim_scope.allowed` 的某一桶；`scope` 写清适用范围、`uncertainty` 写清尚未验证之处。

### 5.（decision_review）画 argument-map
`decision`（决策问题）+ `criteria[]`（判据轴）+ `alternatives{方案名:{supports:[claim_id], risks:[claim_id]}}`。每个 claim_id 必须存在于你写的账本。

## 产物（用写文件工具，别手拼）
- `<wd>/synthesis/claim-ledger.json` — 见 [claim-ledger.schema.json](../schemas/claim-ledger.schema.json)。
- `<wd>/synthesis/argument-map.json` — 见 [argument-map.schema.json](../schemas/argument-map.schema.json)（decision_review 必需；其余类型可省）。

## 只回主控一行
`{"status":"done","n_claims":<int>,"n_strong":<int>,"has_argument_map":true|false}`。**绝不**回全文或长引文；dossier 由主控用 `synth.py dossier` 确定性装配。

## 铁律
- **只用已获取全文的证据**支撑 claim；abstract-only 的证据不得进 `supporting_evidence`（`check` 会挡）。
- **反证必收**；有矛盾证据时 `uncertainty` 必须写明。
- **不新增证据、不改证据**——你只组织 evidence-ledger 里已有的单元；查无支撑的论断标 `speculative` 或不写。
