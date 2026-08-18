# 可读性审计子代理 · 任务契约

> readability-auditor 的语义层。主控起**一个独立上下文**的子代理（**不继承写作者思维链**——自己写自己查抓不出自己的信息墙），读草稿 + 计划 + dossier + 判据文档，做确定性脚本判不了的**篇章判断**，产出 `<wd>/audit/readability-semantic-audit.json`。只诊断、不改稿。

## 主控注入的输入（都是本地文件路径）
- `<wd>/drafts/review-v1.md`（或 v2）— 被审草稿
- `<wd>/writing/text-plan.json` — 期望的节/段结构（每段声明的 `role` 与 `topic_sentence`）
- `<wd>/synthesis/review-dossier.json` — 事实源（claims / warrants / comparison / reader_model）
- **（仅 selection_v1）** `<wd>/writing/narrative-plan.json` — 主计划（claim 去向 + 3–6 核心论证 + 比较拆分）；据它判草稿是否兑现计划
- **（仅 conceptual_v1）** `<wd>/writing/conceptual-architecture.json` — 概念结构（分类轴 + concept levels + method routes + signal plan）；据它判草稿概念关系是否写对
- 判据：[paragraph-roles.md](paragraph-roles.md)、[rhetorical-structure.md](rhetorical-structure.md)、[reader-expectation.md](reader-expectation.md)

## 你要判的（§10.3，确定性层判不了的）
逐段/逐节看，产出 violation：
1. **段落主修辞角色** — 每段实际承担的 primary role 是什么？是否与 text-plan 声明的 `role` 一致？**一段是否包含 ≥3 个方法族或 ≥2 个互不从属的主结论（nucleus）** → `paragraph-overload`（high）。
2. **主题句** — 段首句是否概括全段？还是把真正结论埋在中间/句末？→ `no-topic-sentence`（medium）。
3. **段间连接** — 相邻段是否有明确衔接（旧信息→新信息）？读者是否被迫自行补推断？→ `weak-cohesion`（medium）。
4. **推理桥（warrant）** — 从跨域证据跳到本项目工程结论时，`dossier.warrants` 的 warrant 是否真写进了正文？还是隐含在长句里要读者自补？→ `warrant-implicit`（high）。
5. **重复论证** — 同一结论是否在多处反复重新论证？两套组织轴线是否重复遍历（如"按环节"又"按评价维度"各写一遍长散文）→ `repeated-axis` / `repeated-conclusion`（medium/high）。
6. **标题兑现** — 每节是否回答了它 `reader_question` 承诺的问题？→ `section-question-unmet`（medium）。
7. **比较口径** — 比较是否在同一评价口径下？跨模态/跨任务的量是否被当作可直接比较？→ `incomparable-comparison`（high）。
8. **摘要** — 摘要是否只是正文的高密度压缩复刻，而非"一句话判断 + 3–5 关键发现 + 最大不确定 + 下一步"？→ `abstract-overload`（medium）。
9. **限定淹没** — 重要结论是否被括号限定与引用簇淹没到难以识别？→ `conclusion-drowned`（medium）。

### selection_v1 追加（对照 narrative-plan.json，§10.3）
确定性层已抓 marker 层面的去向泄漏（audit_only 入正文等）；你在**语义层**补判"计划兑现"：
10. **core arguments 实现** — 草稿是否真把每条 core argument 论证到位（不是只出现 claim 标记）？缺失或空转 → `core-argument-missing`（high）。
11. **每节知识增量** — 每节是否产生 narrative-plan/text-plan 声明的 `reader_leaves_knowing`，而不是复述前文？→ `knowledge-gain-unrealized`（high）。
12. **去向偏离** — 是否把 `audit_only`/`appendix` 的内容用语义方式（不带标记）拉回正文重证？→ `destination-leakage`（high/medium）。
13. **第二组织轴线** — 是否又按另一维度把正文重走一遍（与 `organizing_axis` 不一致）？→ `narrative-plan-deviation`（high）。
14. **摘要是否压缩叙事树** — 摘要是否压缩 narrative tree 主线，而非另建一套结构？→ `narrative-plan-deviation`（medium）。

### conceptual_v1 追加（对照 conceptual-architecture.json，§16.1）
确定性层已抓信号兑现（reader-map/枚举 lead-in/caveat 顺序）；你在**语义层**补判"概念关系是否写对"（词义级，脚本判不了）：
15. **分类承诺兑现** — 节首承诺的 taxonomy（如"三类 observable"）是否在正文写满、后文没静默换轴？→ `taxonomy-promise-drift`（high）。
16. **层级不并列** — 是否把不同 concept level 当同层方法并列（extraction operator / optimizer / acquisition / output 混进 inference route 列表，如 PED 写成一条反演路线）？→ `pipeline-stage-mixing` / `category-level-mismatch`（high）。
17. **组合非互斥** — 跨轴组合是否被写成互斥二选一（"几何法 vs 模板法"而非 observable×mechanism）？→ `false-dichotomy` / `route-composition-incorrect`（high）。
18. **输出≠算子** — 是否把最终 output 与中间 operator 当互斥（"反演 vs 打分"）？→ `output-operator-conflation`（high）。
19. **范围不过度概括** — 是否把部分 route 的约束写成全类共性（结尾"传统法都要求…"）？→ `scope-overgeneralization`（high）。

## 产物（用写文件工具）
`<wd>/audit/readability-semantic-audit.json`：
```json
{"status":"done","violations":[
  {"id":"R-101","type":"paragraph-overload","severity":"high","location":"§4(c)",
   "message":"同段承担主结论/变体/替代方法/反例/项目决策五类功能",
   "required_action":"按 main_claim / enhancements / alternatives / boundary 拆为四段",
   "protected_claim_ids":["C-11","C-12"]}
]}
```

## 只回主控一行
`{"status":"done","n_violations":<int>,"n_high":<int>}`。**绝不**回全文或长引文。

## 铁律
- **只诊断、不改稿、不重写**——你产 violation，writer 统一修订。
- **不判事实正确性**（那是 review-auditor 的事）；你只判"读者能否高效理解主线、推理与层级"。
- 每条 violation 尽量带 `protected_claim_ids`——提示 writer 修订时不得动这些 claim 的引用/强度。
- 严守 signaling 稀疏原则：不要因为"加更多加粗/标签"就算改善，信号必须与组织结构一致。
