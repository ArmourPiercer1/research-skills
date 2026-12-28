# 模式 — 三档如何伸缩阶段与预算

开工前（阶段 0）先和用户定档，把 `mode` 写进协议。三档共用同一条回路，只在**滚雪球轮数、是否 OCR/读全文、抽取深度、预算**上伸缩。

| 维度 | quick 速览 | standard 标准（默认） | deep 深研 |
| --- | --- | --- | --- |
| 走的阶段 | 0(轻)→1→2→6(短)→7 | 0→1→2→3→4→5→6→6.5→7 | 同 standard，且阶段 3/6 多轮至饱和 |
| 滚雪球（阶段 3） | 跳过 | 1 轮 | 多轮，直到饱和或预算到顶 |
| 语料接入（阶段 4，委托 evidence-extraction） | 跳过（仅摘要级） | 每篇一个抽取子代理并行；只读你放进 `<wd>/pdfs/`、`<wd>/ocr/` 的本地全文 | 同 standard |
| 证据抽取（阶段 5） | 摘要级要点，不建账本 | 子代理抽 v2 证据单元（claim_type/directness/假设/局限） → `evidence.py validate` → `ingest` 吐 evidence-ledger | 同 standard，多证据/更细维度 |
| 综合（阶段 6，委托 literature-synthesis） | 短综合，不建账本 | claim-ledger（强度校准 + 三通道 + warrant/claim_relations/terminology）+ dossier（含 comparison.cells）；闸 `synth.py check` | + argument-map/matrix，多轮至饱和 |
| 计划（阶段 6.5，委托 review-writer PLAN） | 跳过（无 dossier，不建计划） | reader-brief/message-map/text-plan/terminology-map；闸 `plan.py check`（覆盖/角色/reader_question） | 同 standard |
| 写作+双审计（阶段 7，委托 review-writer/auditor/readability-auditor） | 摘要级速览（明标非全文接地，无计划/审计） | writer 按 text-plan draft → 事实审计 `audit.py gate` ∥ 可读性审计 `readability.py gate` → 受约束修订(`plan.py revlog`) → **双闸** strip 出干净 review.md | 同 standard，规模更大 |
| 典型预算 | max_sources≈10, iterations=0, queries≈6 | max_sources≈25, iterations=1, queries≈12 | max_sources≈60+, iterations≥3, queries≈25+ |
| 主产物 | 阅读清单 + 短综合（3–5 段） | 语料 + 证据账本 + 论点账本 + dossier + **审计过的**综述 | 同 standard，规模更大 |
| 兜底 | — | — | 需 PRISMA/meta 时把系统性综述交给 `deep-research` |

## review_type 与 mode 正交
`mode` 定**深浅**（工作量/滚雪球轮数/预算），`review_type` 定**体裁与目的**（decision_review / narrative / scoping / systematic_mapping / state_of_the_art）——两者阶段 0 分别定。同一 mode 下换 review_type，`review-writer` 选不同模板、报告结构与结论方式明显不同（decision 给带强度的推荐、scoping 只绘版图不排名）。

## 判档提示
- 用户说"快速看看/有哪些代表作/先给我个清单" → **quick**。
- 默认、"帮我做个文献调研/综述" → **standard**。
- "系统性/详尽/穷尽/要覆盖全/写正式综述" → **deep**（并在阶段 0 提示可 handoff `deep-research` 上 PRISMA/meta）。

## 伸缩的本质
预算是**硬顶**：任一 `max_*` 触顶即停止扩展，进入收口。停止时若覆盖不达标（有子问题 0 命中、或概念矩阵有关键空列），**显式在综述"覆盖局限"里报告缺口**，连同 `unacquired.md`，绝不假装完整。升档 = 放宽预算 + 多滚几轮，回路本身不变。
