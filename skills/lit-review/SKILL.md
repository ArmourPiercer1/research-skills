---
name: lit-review
description: 端到端文献调研编排入口——把一个主题做成"你自备 PDF 经 OCR 的真实文献语料 + 每条结论强度校准且经独立审计的结构化综述"，复用兄弟 skill（检索/OCR/证据抽取/综合/写作/审计/入库），按 规划→接地检索→引用滚雪球→语料接入→证据账本→论点账本→成稿→独立审计 的回路推进。本仓库不提供文献下载，全文由用户自己的渠道提供。Use when the user wants 文献调研 / 文献综述 / 文献回顾 / 研究现状梳理, or a literature review that surveys and synthesizes multiple papers on a topic. 单篇已知论文 → 先自行取得全文，再交给 evidence-extraction / literature-ingest；重型 PRISMA/meta 系统性综述 → 交给 deep-research。
license: MITNC-1.0
---

# lit-review

> **路径约定（跨 agent）**：`${SKILL_DIR}` = 本 `SKILL.md` 所在目录；`${SKILLS_ROOT}` = 所有 skill 的公共安装根（即 `${SKILL_DIR}/..`）。已配置依赖根时优先用 `rs run <skill> <script>`；文中的 `uv run --no-project` 是零配置兜底。直接调用脚本时请把这两个占位符替换为实际绝对路径（或先 export），不要硬编码 `~/.claude`。

把一个研究主题，做成两个一等交付物：**① 真实获取的文献语料（PDF + 可选 OCR 的 Markdown）**，**② 基于该语料、经"证据账本 → 论点账本 → 独立审计"链路产出、每条结论都强度校准且可核验的结构化综述**。

本 skill 只做**编排**：检索、OCR、证据抽取、综合、写作、审计、入库都**复用兄弟 skill**（映射见 [references/tool-map.md](references/tool-map.md)）；**全文由你自备**（见[语料接入](references/acquisition.md)），本仓库不含任何下载器。你的职责是把它们串成这条回路——

> **规划 → 接地检索 → 引用滚雪球 → 语料接入 → 证据账本 → 论点账本 → 成稿写作 → 独立审计**

五个贯穿始终的 leading word：**候选池**（唯一真相源）、**接地**（引用只能来自候选池里真实检索到的记录）、**滚雪球**（沿引用图扩覆盖）、**概念矩阵**（论文 × 概念，写作只看它）、**饱和**（新一轮几乎无新增即停）。

## 候选池与接地（贯穿全程的硬约束）

所有检索到的文献都进**候选池** `pool.json`，由自带脚本 `scripts/litpool.py` 确定性维护（去重、出处台账、筛选标签、获取状态、矩阵/清单导出、引用核验）。标准调用：

```powershell
uv run --no-project python "${SKILL_DIR}/scripts/litpool.py" <子命令> --pool "<工作目录>/pool.json" <参数>
```

脚本纯标准库、零依赖、跨平台；子命令速览见 [references/tool-map.md](references/tool-map.md#litpool) 或 `litpool.py <子命令> -h`。

**接地铁律（正向表述，始终生效）：**
- 综述里每条引用写成 `[@id]`，且该 `id` 必须是候选池中一个 **included 且已获取全文（`acquisition=acquired`）** 的条目——池只装真实检索到、带真实 DOI/URL 的记录。standard/deep 的正式报告在阶段 7 由 `litpool.py check --require-fulltext` 强制：孤儿引用**或非全文引用**即失败。
- **报告必须基于全文撰写，不得只凭摘要**：仅有摘要（`abstract-only`）或未获取全文的条目**不得作为报告引用**——它们进 `unacquired.md` 与综述"覆盖局限"作缺口说明，绝不作论据。
- 每条综合判断都挂 **来源定位**（概念矩阵单元格的 原句 + 章节/页），且原句来自**全文**。
- 已获取全文中查无此据时，写"未在已获取全文中找到"，而非凭记忆或摘要补全。
- （`quick` 速览是**摘要级例外**：不取全文、产物明标"基于摘要的速览、非全文接地报告"，不适用本条全文强制；见「模式」。）

## 质量链（证据 → 论点账本 → 篇章计划 → 成稿 → 双审计）

standard/deep 不"从概念矩阵直接生成文章"，也**不"成稿后自由润色"**（会删限定、改强度、错配引用）。全文经**结构化证据 → 论点账本 → 篇章计划 → 成稿 → 事实审计∥可读性审计**五层，每层一个兄弟 skill、每个接缝一个类型化磁盘产物（全文只进抽取子代理，下游读紧凑 JSON——防火墙贯穿全链）：

| 层 | 兄弟 skill | 产物 | 确定性闸 |
| --- | --- | --- | --- |
| 证据抽取 | `evidence-extraction` | `extract/<id>.json`(v2) → `evidence/evidence-ledger.jsonl` | `evidence.py validate` |
| 论点综合 | `literature-synthesis` | `synthesis/{claim-ledger,argument-map,review-dossier}.json`（dossier 含 warrants/claim_relations/terminology/comparison.cells） | `synth.py check` |
| 主叙事选择（仅 selection_v1） | `review-writer`(narrative-planner) | `writing/narrative-plan.json`（100% claim 去向 + 3–6 核心论证 + 比较拆分） | `plan.py check`(selection_v1 分支) |
| 篇章计划 | `review-writer`(plan) | `writing/{reader-brief,message-map,text-plan,terminology-map}.json` | `plan.py check` |
| 概念结构（仅 conceptual_v1） | `review-writer`(conceptual-structure-planner) | `writing/conceptual-architecture.json`（logic_shape + concept-level 轴 + method routes + signal plan） | `conceptual.py check` |
| 语义提纲闸（仅 selection_v1） | `readability-auditor`(semantic-outline-reviewer) | `writing/semantic-outline-audit.json` | `plan.py outline-gate` |
| 成稿写作 | `review-writer`(draft) | `drafts/review-v1.md`（带 claim 标记） | —（只读 dossier + text-plan） |
| 事实审计 | `review-auditor` | `audit/audit.json` | `audit.py gate` |
| 可读性审计 | `readability-auditor` | `audit/readability-audit.json` | `readability.py gate` |
| 编辑建议层（Fast Track 可选） | `readability-auditor`(global-logic-reviewer) ∥ `prose-editor` | `writing/{global-edit-plan,prose-review,edit-log}.json` | **非闸**（只诊断，writer 选择性采纳） |
| 发布面检查（strip 后） | `readability-auditor`(surface) | `audit/surface-check.json` | `readability.py surface`（fastpath 必跑） |
| 受约束修订 + 打包 | `review-writer`(revise) | `writing/{combined-violations,revision-log}.json` → `review.md` | `plan.py revlog` + `audit.py strip --readability`（双闸绑定） |

调用一律**按绝对路径起兄弟脚本/子代理**（`${SKILLS_ROOT}/<name>/...`，同 mineru 先例），不 import。`pool.json` 只由本 skill 的 `litpool.py` 改写（单写者）。事实审计与可读性审计**独立并行**、优化目标不同（正确 ≠ 清楚 ≠ 易读）；**不新增自由重写节点**——writer 先 plan 再 draft，修订只按两审计的 violation 受约束地改一次。

> **可选延期件**：检索/书目层的 `research-retrieval`（Work/Report 去重、known-item recovery、按来源边际收益）本轮未建，是已记录的接缝；发现层仍为 OpenAlex+S2+Zotero(+可选 WoS)。

## 失败闭合纪律（fail-closed；standard/deep 硬约束）

skill 里的自然语言规则可能因上下文压缩、子代理换弱模型、gate 未执行而失效——故关键约束由**脚本非零退出**兜底，且**任一闸失败即停**：

- **全文失败不得变可引摘要**：拿不到全文的条目只进 `unacquired.md` 与"覆盖局限"，**绝不**临时改成可引用。
- **任一 gate 非零退出 → 停 + 结构化报告**（卡在哪、为什么、下一步），**绝不**带病续跑写作/发布。gate = `evidence.py validate` / `synth.py check` / `plan.py check` / `audit.py gate` ∥ `readability.py gate` / `plan.py revlog`（各自 fail-closed；两审计并行、都要过）——fastpath 时 strip 后还跑 `readability.py surface`（发布面检查；强规则 high 即拦）。编辑建议层（global-logic-reviewer / prose-editor）**不是闸**：只诊断、不进 combined-violations、不参与 fail-closed 判定。
- **schema 校验失败不得续写**：sidecar/账本畸形先修，再往下。
- **被迫降档须重标**：若因工具缺失只能降到 quick，**重标报告类型与标题**为"基于摘要的速览"，并记进 `run-manifest.fallbacks_triggered`——不静默降级。
- **环境/secret 检测只走 preflight**：任何外部能力（WoS 检索、MinerU OCR）开跑前，用其 `scripts/preflight.py --json-only` 探测能力（见各 skill 的 *Mandatory preflight contract*）；**绝不**自行读 `.env` / 打印环境变量 / `Get-ChildItem Env:` / 枚举 conda·Python / import-test 依赖。缺能力按快照 `status` 走**预定 fallback** 并记 `run-manifest`，不自探、不静默。
- 每个闸的退出码与每次降级都写进 `run-manifest.json`（`litpool.py manifest --gate/--fallback`），事后可归因 skill-vs-harness。

## 模式

开工前先定档（细则与伸缩规则见 [references/modes.md](references/modes.md)）：

- **quick 速览** — 阶段 0(轻)→1→2→短综合 + 阅读清单。不滚雪球、不取全文/OCR；产物是**摘要级速览**（明标"基于摘要、非全文接地报告"），不受"报告须全文接地"约束。要正式的全文接地综述用 standard/deep。
- **standard 标准（默认）** — 阶段 0→7 全流程，滚雪球 1 轮，本地 PDF + OCR + 走完整**质量链**（证据账本 → 论点账本 → 成稿 → 独立审计）。
- **deep 深研** — 多轮滚雪球至饱和；需要 PRISMA/meta 级严谨时把系统性综述**交给 `deep-research`**（不在此重复）。

> **综述类型（review_type）与模式正交**：`mode` 定**深浅**（工作量、滚雪球轮数、预算），`review_type` 定**体裁与目的**（decision_review / narrative / scoping / systematic_mapping / state_of_the_art）——阶段 0 两者都定，写作时按 review_type 选 `review-writer` 模板。同一主题换 review_type，报告结构与结论方式明显不同。

> **WoS 强化检索**（可选增强）按档位缩放：quick=仅摸底 / standard=摸底+补缺 / deep=全触点，详见下节。

## <a id="wos-boost"></a>WoS 强化检索（可选增强 · 需 wos-research）

发现层默认是 OpenAlex + Semantic Scholar（宽召回）+ Zotero 引用图谱（滚雪球）。装了 `wos-research` skill（需 `WOS_API_KEY` + SPECTER2 权重 + Python 3.11/3.12）时，可把它这台"相关性反馈驱动、带集合级检索质量系数 Q"的严谨 WoS 引擎挂进回路，补齐一条**严谨、可迭代、相关性分级的数据库臂**。它是**可选增强**：缺 key / 缺权重 / 解释器不符时，**静默回落**到默认发现层、不报错（依据见 [references/methodology.md](references/methodology.md) §五）。

**三个触点（挂在既有阶段上，不新增阶段）：**
- **A · 阶段 0–1 摸底**：跑 wos-research **`quick` 档**，校准**术语/景观**、探"是否已有综述"、产出**相关性分级的优质种子集**回灌阶段 1/3。用摸底档而非深检档——目的是在你还不了解领域时先建立理解，而不是此刻追求完整（这正化解"启动即深检、判断不了深度匹配"的顾虑）。
- **B · 阶段 3 并行数据库臂（仅 deep）**：与 Zotero 滚雪球并行跑一轮 wos-research **`standard`**，兑现"数据库检索 + 滚雪球"的混合策略（更高召回）。
- **C · 阶段 6 定向补缺 + 饱和审计**：当 `litpool.py stats` 标出 GAP 子问题 / 概念矩阵空列时，对**这些具体缺口**发定向 WoS 检索。此刻你已懂领域、能判断深度是否匹配；WoS 的 Q 还可作**可辩护的饱和证据**（新增 included 极少即印证饱和）。深度**按场景自适应**：standard 默认一轮 WoS + 一次 Q；deep 或用户明确要更严时走完整收敛 skill。

| mode | WoS 触点 |
| --- | --- |
| quick | 仅 A（极轻摸底） |
| standard | A + C |
| deep | A + B + C |

**触发纪律**：每个触点**先征询再触发**——先说明拟用的 query / 档位 / 预算（WoS Starter 有 5000 req/day 配额），用户确认后再发。

**结果入池**：wos-research 在自己的 `wos-research-<slug>/` 工作目录跑、维护自己的 pool 与 Q 审计；lit-review 只把其分级结果 import 进本池——`litpool.py add --json <wos结果> --via wos`，再据相关性分映射筛选标签（`relevance_score≥τ → tag --relevance included`；`times_cited → --quality`）。连续分留在 wos 池，靠 `via=wos` + `detail` 可回溯。精确命令见 [references/tool-map.md](references/tool-map.md#wos)。

## 工作目录

在当前工作区建**一个共享的 `lit-review/` 目录**，其下**每个调研项目一个 `<主题短横线slug>/` 子目录**——本次调研的工作目录（下文 `<工作目录>`，tool-map 里记作 `<wd>`）即 `lit-review/<主题slug>/`。同一工作区多次调研并列为 `lit-review/{<slug_1>, <slug_2>, …, <slug_n>}/`，互不干扰。

该目录内含 `pool.json`、`run-manifest.json`（可观测性）、`preflight/`（各 skill 能力快照 `<skill>.json`）、`pdfs/`（**你自备的** PDF）、`ocr/`（结构化全文 + OCR 全文）、`extract/`（每篇 v2 证据 sidecar `<id>.json`）、`evidence/evidence-ledger.jsonl`（扁平证据账本）、`project-observations.json`（可选，项目观察）、`synthesis/`（claim-ledger / argument-map / review-dossier）、`writing/`（reader-brief / message-map / text-plan / terminology-map / combined-violations / revision-log）、`drafts/`（review-v1/v2）、`audit/`（audit.json / readability-audit.json 等），及最终产物（`review.md`、`reading-list.md`、`unacquired.md`、`matrix.md`）——**你放进去的全文与调研报告都落在这个项目子目录下**。后续所有 `litpool.py` 调用都用 `--pool "<工作目录>/pool.json"`；六个兄弟 skill 的脚本/子代理都读写**同一个** `<工作目录>`。用户要求归档时才在阶段 7 走 `--archive`。

## 工作流（严格按阶段顺序；每阶段满足**完成判据**才前进，gate 失败即停并报告）

### 阶段 -1 · 能力预检（Capability Preflight；紧接 Stage 0 建目录之后、任何检索/OCR 之前）
把"这台机器上哪些可选能力可用"一次性探清并写成结构化快照，供全程复用——**主控每种能力只预检一次**，下游子代理复用快照、不重复检查。
- **建目录**：`mkdir <工作目录>/preflight`（`<工作目录>` = Stage 0 将 `init` 的 `lit-review/<slug>/`，可先建）。
- **逐 skill 预检（唯一检测入口）**：对**本次计划启用**的可选能力各跑一次其 preflight，输出落快照：
  - **mineru-ocr**（standard/deep 都要，供 PDF 兜底 OCR）：`uv run --no-project python "${SKILLS_ROOT}/mineru-ocr/scripts/preflight.py" --json-only > "<工作目录>/preflight/mineru-ocr.json"`
  - **wos-research**（仅当计划用 WoS 强化检索）：在你选定的 wos 解释器下 `python "${SKILLS_ROOT}/wos-research/scripts/preflight.py" --json-only > "<工作目录>/preflight/wos-research.json"`
- **据快照规划**（只读 JSON，不自探）：`status=available` → 正常启用；`degraded`（如 wos 缺 SPECTER2）→ 计划 BM25-only 降级；`unavailable`（如缺 MinerU key）→ 计划**预定 fallback**（结构化全文/PDF 文本层优先），并把该降级记进 `run-manifest.fallbacks_triggered`。`needs_user`/`agent_can_offer` 缺口按各 skill setup 引导（agent 代做先征同意）。
- **并入 manifest**：Stage 0 建好 `run-manifest.json` 后，用 `litpool.py manifest --pool "<工作目录>/pool.json" --import-snapshot "<skill>=<工作目录>/preflight/<skill>.json"` 把每份快照并进 `tool_availability`（`source=preflight`，禁止手写 true/false）。
- **完成判据**：计划启用的每种能力都有 `<工作目录>/preflight/<skill>.json`；其 `status/capabilities/runtime` 已并入 `run-manifest.tool_availability`；后续任何工具调用都据此快照决策。

### 阶段 0 · 立题与协议
- 与用户把模糊主题澄清成：**聚焦问题 + 3–5 个子问题 + 概念（矩阵初始列）+ 纳入/排除标准 + 预算(max_sources / max_snowball_iterations / max_queries) + 模式**。可用 `mcp__deepseek_search__research` 快速摸清主题边界与术语。（装了 wos-research 时，可选做 **WoS 摸底 · 触点 A**：先征询再触发，见 [WoS 强化检索](#wos-boost)。）
- **定综述类型（review_type）与用途**：与用户确认 `review_type`（decision_review / narrative / scoping / systematic_mapping / state_of_the_art）+ `purpose` + `audience` + `claim_scope{allowed, disallowed}`（+ decision_review 的 `decision_context{system, phase, alternatives}`）。字段见 [schemas/protocol.schema.json](schemas/protocol.schema.json)。**报告必须开篇声明**"报告类型 / 目的 / 受众 / 结论适用范围"——回答"为什么写、为谁写、用于什么决策"。
- 把这份 mini-protocol 用 `litpool.py init --topic "..." --protocol-json '{...}'` 写入候选池（含 review_type 等；`litpool` 原样存任意协议 JSON）。
- **建 run-manifest**：`litpool.py manifest --pool "<工作目录>/pool.json" --init --json '{"mode":"...","tool_availability":{"mineru-ocr":{"status":"unknown"},"wos-research":{"status":"unknown"}}}'` 写 `run-manifest.json`（记 mode/review_type/skill commit；工具可得性**初值 `unknown`、不猜**）。随即把阶段 -1 的能力快照并入：`litpool.py manifest --pool "<工作目录>/pool.json" --import-snapshot "mineru-ocr=<工作目录>/preflight/mineru-ocr.json"`（计划用 WoS 时再加 `--import-snapshot "wos-research=<工作目录>/preflight/wos-research.json"`）——`tool_availability` 全部来自 preflight（`source=preflight`），不手写 true/false。
- **Gate（standard/deep）**：把协议（含 review_type + claim_scope）回显给用户，确认范围后再检索。
- **完成判据**：`pool.json` 已建，协议含 聚焦问题 + ≥3 子问题 + ≥2 概念列 + 纳入标准 + 预算 + **review_type + claim_scope**；`run-manifest.json` 已建。

### 阶段 1 · 种子检索
- 逐个子问题设计 2–5 条查询，跨库取**多样化**种子集：OpenAlex（HTTP API 或你惯用的客户端）+ Semantic Scholar（`search_semantic_scholar`）；灰文献/工程主题可加 `mcp__deepseek_search__research`。精确调用见 [references/tool-map.md](references/tool-map.md)。触点 A 的 WoS 分级种子（若已跑）在此 `--via wos` 入池并映射筛选标签（见 [WoS 强化检索](#wos-boost)）。
- 每批结果 `litpool.py add --via query --detail "<库:查询>"`（整理成 JSON 数组用 `--json` 批量）。
- **完成判据**：每个子问题都有种子命中；池规模约 5–15；`add` 输出的 new/merged 计数已记录（作后续饱和基线）。

### 阶段 2 · 筛选与质量分级
- **两遍相关性**：先按 标题+摘要 快筛，幸存者留待全文；对每篇 `litpool.py tag --relevance included|excluded|maybe`。
- 排除必记**一词理由**（`--reason 离题|太旧|非同行评审|重复|不可得`）。
- 质量启发式打 `--quality high|med|low`（依据 venue / 被引 / 时效 / 是否掠夺性 / 预印本；细则见 [references/methodology.md](references/methodology.md)）。
- **完成判据**：每个种子都有 relevance 标签；每个 excluded 都带理由。

### 阶段 3 · 引用滚雪球（quick 模式跳过）
- 对每个 **included 且有 DOI** 的条目，沿引用图三向扩展：后向 `get_references`、前向 `get_citations`、相似 `find_related`（zotero MCP）。
- 新命中用**阶段 2 同一套标准**即时筛，入池标 `--via backward|forward|similar --detail "from <种子id>"`。
- **迭代停止（饱和）**：当一整轮扩展的 `add` 报告新增≈0，或触及 `max_snowball_iterations` / `max_sources`。`litpool.py stats` 查覆盖与增量。
- **（仅 deep · 触点 B）** 可与滚雪球并行跑一轮 wos-research `standard` 作严谨数据库臂（先征询），命中 `--via wos` 入池——数据库检索 + 滚雪球的混合覆盖，见 [WoS 强化检索](#wos-boost)。
- **完成判据**：最近一轮无新增 included（饱和），或预算到顶——两者先到即停。

### 阶段 4 · 语料接入（本地全文；每篇一个子代理并行；上下文防火墙；quick 跳过）
**本仓库不提供下载。** 进这一阶段前，主控先和用户确认「全文从哪来」，然后只做**接入与校验**，不碰"怎么拿到的"：

| 来源 | 放哪 | 处理 |
|------|------|------|
| 你下载/导出的 PDF（默认） | `<工作目录>/pdfs/<id>.pdf` | 直接算 `acquired`；需要 Markdown 时 OCR 一档 |
| 你已有的 Markdown 全文 | `<工作目录>/ocr/<id>/<id>.md` | 直接算 `acquired`，不再 OCR |
| 你自己的下载脚本/MCP/订阅服务 | 由你在仓库外运行 | 仓库不内置、不代管，只要最后落到上面两个位置 |
| 拿不到 | — | 标 `abstract-only` + `reason`，进 `unacquired.md`，**不作报告引用** |

文件名与池内 id 不一致时用 `litpool.py setpath --id <id> --pdf <路径> [--ocr <路径>]` 显式登记。完整交接契约见 [references/acquisition.md](references/acquisition.md)。

- **扇出判据（standard/deep）**：included ≳5 篇 → 对**每篇** included 按 [`${SKILLS_ROOT}/evidence-extraction/references/extraction-subagent.md`](../evidence-extraction/references/extraction-subagent.md) 起一个子代理（Task/Agent 工具），**并发上限 4–6**；≤4 篇的小集可内联。**quick 整档跳过**阶段 4–5。起子代理时**注入 mineru 能力快照**（阶段 -1 的 `<工作目录>/preflight/mineru-ocr.json` 的 `status` + `runtime.resolved_command_prefix`）——子代理据此决定是否 OCR，**不自跑 preflight、不自探 key**（"云端无 key 且无本地运行时"才是 `status=unavailable`；有本地模型时 `capabilities.ocr` 仍为 true，OCR 走 `--backend auto`）。
- **每个子代理在自己上下文内**读**本地** PDF/OCR 产物（有 `<id>.md` 直接用；只有 PDF 且快照 `available` 才调 `mineru-ocr` 转）；把接入状态/路径 + **逐概念多条 v2 证据单元**（`{claim, claim_type, directness, assumptions, limitations, quote(≤1–2句), locator}`）+ 全文级 `summary` + `emergent_findings` 写进 v2 sidecar `<工作目录>/extract/<id>.json`；**只回主控一行**——主控**从不**收到全文/长引文。
- **上下文防火墙**：主控峰值 = 元数据候选池 + 概念矩阵（claim/locator）+ 每篇 summary（都 compact），**从不累加 Σ 全文**；证据账本渲染只到 claim/directness、`ingest` 只回摘要 → 全文与长引文全程不进主控。
- **完成判据**：每个 included 要么 acquired（本地全文存在且可读出正文），要么 abstract-only/failed——归约后由 `unacquired.md` 收口（仅摘要/未获取者不可作报告引用、只作覆盖局限）。**判据只看文件，不看获取渠道。**

### 阶段 5 · 证据校验 + 单写者归约（核心接地层；quick 简化为摘要级）
- **抽取在子代理内完成**（见阶段 4 契约）：v2 证据单元（每概念列可多条，带 `claim_type/directness/assumptions/limitations`，无据留空、不虚构、**不擅自加列**）+ `summary` 进各自 sidecar。
- **校验闸（fail-closed，归约前必跑）**：`evidence.py validate --dir "<工作目录>/extract" --concepts "<协议概念列;分号>"`（`${SKILLS_ROOT}/evidence-extraction/scripts/evidence.py`）——强制 v2 字段、`theoretical⇒assumptions`、`acquired⇒locator`、`abstract-only⇒concepts 空`、无自增列。**非零即停、别 ingest**。
- **归约（唯一写者；主控跑一次）**：`litpool.py ingest --pool "<工作目录>/pool.json" --dir "<工作目录>/extract"`——把 acquisition/路径/summary + **每概念投影一个紧凑池单元格**一次性落 `pool.json`，并吐 `evidence/evidence-ledger.jsonl`（扁平证据账本，供综合/审计）。单进程、原子、无竞态、幂等。再 `litpool.py matrix --out "<工作目录>/matrix.md"`（可加 `--view evidence` 出证据视图）与 `litpool.py unacquired --out "<工作目录>/unacquired.md"`。
- **续跑 / 再滚**：sidecar 即 checkpoint——缺 sidecar 的 id 才重派、`ingest` 幂等；阶段 3 再滚出新 included → 只对**新增 id**扇出、再 validate + ingest。
- **完成判据**（不变）：included 集在协议概念列的关键单元格已填且带 locator、**且只来自全文**；`evidence-ledger.jsonl` 已生成；无"关键列全空"漏洞。

### 阶段 6 · 证据综合与反思（委托 `literature-synthesis`；论证骨架）
不再"据矩阵直接写文章"。先把证据组织成**可审计的论点账本**，再反思饱和。
- **综合（子代理写、脚本校）**：起**一个**综合子代理（独立上下文、不需 MCP），按 [`${SKILLS_ROOT}/literature-synthesis/references/synthesis-subagent.md`](../literature-synthesis/references/synthesis-subagent.md) 读 `meta.protocol` + `evidence/evidence-ledger.jsonl`（+ 可选 `project-observations.json`），产出 `synthesis/claim-ledger.json`（每条 claim 带 strength + 支持/反对/限定证据 + 文献/项目/推断三通道分离 + **工程迁移类 claim 的 `warrant`/`target_conditions`/边界** + 顶层 `claim_relations`（RST 主从关系）/`terminology`）+（比较型/decision_review）`synthesis/argument-map.json`（含 `alternatives` 桶 + **有值 `matrix`**，作比较表的唯一格值来源）。
- **综合闸（fail-closed）**：`synth.py check --claims ... --ledger ... --pool ... [--argmap ...]`——强制"证据可解析且已获取全文、强度校准（strong 需 ≥2 direct 且 ≥2 不同 pool id）、通道分离、**engineering_assessment 必带 warrant+target_conditions**、argument-map/matrix/claim_relations 引用均解析"。非零即停。过后 `synth.py dossier ...` 装配 `synthesis/review-dossier.json`（写作者唯一输入；投影 `warrants/claim_relations/terminology/reader_model/comparison.cells/header.sota_evidence_class`）。
- **反思**：`litpool.py stats` 看覆盖；是否有范围内、预算内的实质缺口或空概念列？缺文献 → 带新查询**回到阶段 1/3**再滚一轮（新增 included 走增量抽取 + validate + `ingest`）；缺概念列（含子代理 `emergent_findings` 提示的新维度）→ 加列并对相关 included **补发抽取子代理**再 validate + `ingest` + 重综合；无则收口。**必要时定位读原文**——`Glob`/`Grep` 在 `<工作目录>/ocr/` 检索、`Read` 具体 `ocr/<id>/<id>.md` 核对（按需少量）。
- **（触点 C · 可选）** 若 `stats` 标出 GAP，可对具体缺口发定向 WoS 检索（先征询）——补缺 + 其 Q 作**可辩护的精度/一致性证据**（注意：Q 是精度/主题一致性代理，**不等于**召回或饱和，见 [methodology §五](references/methodology.md)），命中 `--via wos` 入池。
- **完成判据**：`claim-ledger.json` + `review-dossier.json` 已生成且 `synth.py check` 通过；无新的、范围内的实质缺口（概念饱和），或预算到顶。

### 阶段 6.5 · 篇章计划（委托 `review-writer` PLAN 模式；draft 前置）
综述"正确但难读"的根因是 writer 把表达等同于"把 dossier 所有 claim 压进正文"。故成稿前先出**可审计的篇章计划**、过闸再动笔——**不做成稿后自由重写**（那会删限定/改强度/错配引用）。**模式由 `dossier.writing_pipeline.narrative_planning` 决定（默认 `legacy`）。**

**legacy（默认）**：
- **规划（子代理，只读 dossier）**：起 review-writer 的 PLAN 子代理，只读 `synthesis/review-dossier.json`，产出 `<工作目录>/writing/{reader-brief,message-map,text-plan,terminology-map}.json`——一条主组织轴线、每节 reader_question+takeaway、每段单一修辞角色 + 主题句 + claim_ids + 引用预算；术语放置层只引 `dossier.terminology`、不重定义。契约见 [review-writer/SKILL.md](../review-writer/SKILL.md) 的 PLAN 段。
- **计划闸（fail-closed）**：`plan.py check --dossier "<工作目录>/synthesis/review-dossier.json"`（`${SKILLS_ROOT}/review-writer/scripts/plan.py`，默认从 dossier 推出 `<工作目录>/writing/`）——强制 claim 覆盖 100%（未写入的进 `omitted_claims` 且带理由）、每节 reader_question+takeaway、每段角色∈枚举且唯一、每承证段有引用预算、message-map 3–5 条 takeaway。非零即停。
- **完成判据**：四份 `writing/` 计划产物齐备且 `plan.py check` 通过。

**selection_v1（Narrative Selection v1；draft 前先做信息选择）**——在 legacy 计划闸之外，插入子阶段 6.6–6.10：
- **6.6 主叙事选择（子代理，只读 dossier）**：起 narrative-planner 子代理（按 [`${SKILLS_ROOT}/review-writer/references/narrative-planner.md`](../review-writer/references/narrative-planner.md)）产 `writing/narrative-plan.json`——为 **100% dossier claim 指定去向**（main_narrative / comparison_table / appendix / audit_only / omit_with_reason）+ 组织 **3–6 条核心论证** + 宽比较表拆分合同。**disposition 只进 narrative-plan、绝不回写 claim-ledger**（呈现层决定，非事实）。
- **6.7 派生篇章计划**：据 narrative-plan **派生** `message-map`/`text-plan`/`terminology-map`（takeaway 绑 core argument 且只用 summary_eligible claim；每节声明 surface/argument_ids/knowledge deltas/heading_level；正文段只用 main_narrative claim）。
- **6.8 计划闸**：`plan.py check`（自动走 selection_v1 分支）→ `writing/narrative-plan-check.json` + `writing/narrative-metrics.json`。强制 100% disposition、去向×优先级合法、3–6 核心论证且 core claim 唯一 primary argument、depends_on 无环、比较判据主/附分区完整、message-map/text-plan 交叉对齐、标题不跳级。非零即停。
- **6.9 语义提纲闸（独立子代理，只读计划）**：起 semantic-outline-reviewer 子代理（按 [`${SKILLS_ROOT}/readability-auditor/references/semantic-outline-reviewer.md`](../readability-auditor/references/semantic-outline-reviewer.md)，fresh context、**不读 draft**）产 `writing/semantic-outline-audit.json`——判主线是否唯一、每节是否新增知识、摘要是否可回溯、是否漏重要反证。
- **6.10 提纲闸**：`plan.py outline-gate --plan-check "<工作目录>/writing/narrative-plan-check.json" --semantic "<工作目录>/writing/semantic-outline-audit.json"` → `writing/outline-gate.json`。**plan-check pass 且语义零 high 才准 draft**；非零即停。**fail-closed**：selection_v1 跑不出通过的 narrative plan/outline 就停，须显式改回 legacy 重跑，**不静默降级**（写 `run-manifest`）。
- **完成判据（selection_v1）**：`narrative-plan.json` + 四份计划产物齐备；`plan.py check`(selection_v1) 通过；`semantic-outline-audit.json` 存在；`plan.py outline-gate` 通过。

**conceptual_v1（Conceptual Architecture v1；与 narrative_planning 正交，draft 前先定概念结构）**——当 `meta.protocol.writing_pipeline.conceptual_architecture == "conceptual_v1"` 时，在计划闸之后、语义提纲闸之前插入子阶段 6.8a/6.8b（读 `text-plan` + `dossier`；不改分类事实归属）：
- **6.8a 概念结构计划（子代理，只读 dossier + text-plan）**：起 conceptual-structure-planner 子代理（按 [`${SKILLS_ROOT}/review-writer/references/conceptual-structure-planner.md`](../review-writer/references/conceptual-structure-planner.md)）产 `writing/conceptual-architecture.json`——为每个 body 章节定 **logic_shape**（single_axis / two_axis_matrix / pipeline / tradeoff_space / debate）+ **concept-level 轴**（每轴一个 concept_level，categories 划分该节 claim）+ **method routes**（每条 = observable×mechanism 组合，含 enablers/acquisition/outputs/metrics）+ **rhetorical signal plan**（reader-map / enumeration lead-ins / caveat-before-ranking）。**只组织呈现、不改 claim 的分类事实**（分类正确性归 synthesis）。
- **6.8b 概念结构闸**：`conceptual.py check --dossier "<工作目录>/synthesis/review-dossier.json" --architecture "<工作目录>/writing/conceptual-architecture.json" --text-plan "<工作目录>/writing/text-plan.json"` → `writing/conceptual-architecture-check.json`。强制每 category 至少 1 claim、每 route 是合法 observable×mechanism、同一 claim 不跨轴重复归类、logic_shape 与轴数一致、signal plan 覆盖每主体节。**非零即停；fail-closed**：conceptual_v1 跑不出通过的概念结构就停，须显式改回 off 重跑，**不静默降级**（写 `run-manifest`）。
- **完成判据（conceptual_v1）**：`conceptual-architecture.json` 齐备；`conceptual.py check` 通过。语义提纲闸（6.9）追加判概念一致性（跨轴混淆/轴不稳/路线未组合）；成稿后由可读性闸 `--conceptual-architecture` 审草稿兑现。

### 阶段 7 · 成稿 · 双审计并行 · 受约束修订 · 打包（委托 `review-writer` + `review-auditor` + `readability-auditor`；核心交付②）
- **成稿（子代理，只读 dossier + text-plan）**：起 review-writer 的 DRAFT 子代理，读 `synthesis/review-dossier.json` + `writing/text-plan.json` + 模板（`${SKILLS_ROOT}/review-writer/templates/<review_type>.md`；SOTA 按 `header.sota_evidence_class` 选 benchmark/fragmented/landscape 子型）写 `drafts/review-v1.md`——**严格按 text-plan**（每段以主题句起句、只完成其角色一件事、引用不超预算），开篇声明报告头，承证句尾附 `<!-- @claim <id> @strength <s> -->`，工程迁移 claim 把 `dossier.warrants` 的 warrant 写进正文；**不新增事实/引用、不改 strength、不删限定**。**v1 内两步（摘要后置）**：先写正文，再按最终正文压缩写决策摘要（§0）——摘要 claim 绑定来自 message-map 且**必须锁定在 v1**（`scan_protection` 禁止 v2 增删标记）。
- **双审计并行（编排器各起独立子代理，均不与写作者共享上下文）**：
  - **事实审计**：审计子代理按 [`${SKILLS_ROOT}/review-auditor/references/auditor-subagent.md`](../review-auditor/references/auditor-subagent.md) 写 `audit/claim-evidence-audit.json`；`audit.py gate --draft ... --claims ... --ledger ... --pool ... --subagent ...` → `audit/audit.json`（零 high 才 pass）。
  - **可读性审计**：可读性子代理按 [`${SKILLS_ROOT}/readability-auditor/references/readability-subagent.md`](../readability-auditor/references/readability-subagent.md) 写 `audit/readability-semantic-audit.json`；`readability.py gate --draft "<工作目录>/drafts/review-v1.md" --text-plan "<工作目录>/writing/text-plan.json" --dossier "<工作目录>/synthesis/review-dossier.json" --subagent ...` → `audit/readability-audit.json`（零 high 才 pass）。**selection_v1 追加** `--narrative-plan "<工作目录>/writing/narrative-plan.json" --message-map "<工作目录>/writing/message-map.json"`——审计草稿是否兑现信息去向（audit_only/omit 泄漏、core claim 缺失、须拆表未拆均判 high）；缺 `--narrative-plan` 时 selection_v1 会自判 fail-closed。**conceptual_v1 追加** `--conceptual-architecture "<工作目录>/writing/conceptual-architecture.json"`——审草稿是否兑现概念结构信号（reader-map 缺失、枚举承诺未显性展开、比较未先给不可比 caveat 均判 high）；缺该旗标时 conceptual_v1 会自判 fail-closed。
  - 两审计**优化目标不同、并行独立**：事实审计查引用/强度/范围，可读性审计查密度/结构/连贯 + 修订对事实的保护。
- **合流 + 受约束修订（改一次）**：`plan.py combine --factual "<工作目录>/audit/audit.json" --readability "<工作目录>/audit/readability-audit.json"` → `writing/combined-violations.json`（id 命名空间化）。起 review-writer 的 REVISE 子代理据它**只按 violation 受约束改一次** → `drafts/review-v2.md` + `writing/revision-log.json`（每笔记 action + `citations_preserved`/`strength_preserved`）；`plan.py revlog --revlog "<工作目录>/writing/revision-log.json" --violations "<工作目录>/writing/combined-violations.json"` 校验每 high 已处理且引用/强度保留。
- **编辑建议层（Fast Track 可选，**非闸**）**：仅当 `meta.protocol.writing_pipeline.readability_pipeline == "external_fastpath"` 时，在 combine 之后、REVISE 之前，并行起两个**只读诊断**子代理——global-logic-reviewer（按 [`${SKILLS_ROOT}/readability-auditor/references/global-logic-reviewer.md`](../readability-auditor/references/global-logic-reviewer.md)`，产 `writing/global-edit-plan.json`，≤5 全局问题）与 prose-editor（按 [`${SKILLS_ROOT}/prose-editor/SKILL.md`](../prose-editor/SKILL.md)`，产 `writing/prose-review.json`，≤20 句级问题）。**编辑建议不进 `combined-violations.json`、不进 `revision-log` 必填项**——writer 在受约束修订时按 critical→important→minor 优先级选择性采纳（采纳记录 `writing/edit-log.json`，供 A/B 统计采纳率）；摘要措辞按最终正文重写但 **claim 绑定不变**；与双闸冲突时放弃建议、不绕过闸。
- **复审（两闸都在 v2 上跑；readability 加 `--baseline` 开审计保护）**：`audit.py gate`（对 v2）∥ `readability.py gate ... --baseline "<工作目录>/drafts/review-v1.md"`（对 v2，查修订未破坏 marker/引用/数字/通道标签）。
- **产成品（双闸绑定 + surface 收尾）**：**两闸都 pass** 才 `audit.py strip --draft "<工作目录>/drafts/review-v2.md" --audit "<工作目录>/audit/audit.json" --readability "<工作目录>/audit/readability-audit.json" --out "<工作目录>/review.md"`（任一闸未 pass，strip 拒绝、无干净成品）。strip 后**最后一步**（fastpath 时必跑，default 时可选）：`readability.py surface --review "<工作目录>/review.md" --dossier "<工作目录>/synthesis/review-dossier.json"` → `audit/surface-check.json`（黑名单/残留 marker/写作指引/标题跳级/宽表/摘要缺失；强规则 high 即 fail）——失败即退受约束修订（只改发布面问题、重 strip+surface，**不重跑已 pass 的双闸**）。`litpool.py readinglist --out reading-list.md` + `unacquired.md`；`litpool.py manifest --finalize --gate "plan.gate:0" --gate "audit.gate:0" --gate "readability.gate:0"`（fastpath 时追加 `--gate "surface-check:0"`；**selection_v1 追加** `--gate "narrative-plan.check:0" --gate "semantic-outline.gate:0"`；**conceptual_v1 追加** `--gate "conceptual.check:0"`——概念结构兑现已并入 `readability.gate`，无需单列）。
- **归档（仅当用户要求 `--archive`）**：对每篇 acquired 文献调 `literature-ingest` 入 Zotero + 生成 Obsidian 文献笔记，再用 `obsidian-vault` 以 wikilink/index 组织。
- **完成判据**：`plan.py check` + `audit.py gate` + `readability.py gate`（+ 修订后 `plan.py revlog`）全过；（fastpath 时）`surface-check.json` 通过；`review.md`（无标记、无内部术语）+ `writing/` + `reading-list.md` + `unacquired.md` + `synthesis/` + `audit/`（audit.json + readability-audit.json [+ surface-check.json]）+ `run-manifest.json`(finalized) + 语料齐备；（若归档）Zotero/Obsidian 已落地。

## 完成判定
- 走到阶段 7 且**六道闸全过**（`evidence.py validate` → `synth.py check` → `plan.py check` → `audit.py gate` ∥ `readability.py gate` → 修订后 `plan.py revlog`；standard/deep）+（fastpath 时）`surface-check.json` 通过 +（**selection_v1 时**）成稿前两道闸 `plan.py check`(selection 分支) 与 `plan.py outline-gate` 通过 +（**conceptual_v1 时**）`conceptual.py check` 通过，`review.md`（无标记）+ `writing/`（selection_v1 另含 narrative-plan/narrative-plan-check/narrative-metrics/semantic-outline-audit/outline-gate；conceptual_v1 另含 conceptual-architecture/conceptual-architecture-check）+ `reading-list.md` + `unacquired.md` + `synthesis/` + `audit/` + `run-manifest.json` 齐备，即视为本次调研结束。
- 任一 gate 非零：**停在该阶段**，直接给结构化报告——卡在哪、为什么、下一步（含 `unacquired.md` 里可手动补的文献、`audit.json` 里的 violation 列表）；记进 `run-manifest`。绝不带病续跑（见「失败闭合纪律」）。
