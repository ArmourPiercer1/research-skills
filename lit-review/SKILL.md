---
name: lit-review
description: 端到端文献调研编排入口——把一个主题做成"下载+OCR 的真实文献语料 + 引用可核验的结构化综述"，复用现有检索/下载/OCR/入库 skill，按 规划→接地检索→引用滚雪球→概念矩阵→反思迭代 的回路推进。Use when the user wants 文献调研 / 文献综述 / 文献回顾 / 研究现状梳理, or a literature review that surveys and synthesizes multiple papers on a topic. 单篇已知论文 → 用 paper-fetch-skill；重型 PRISMA/meta 系统性综述 → 交给 deep-research。
---

# lit-review

把一个研究主题，做成两个一等交付物：**① 真实获取的文献语料（结构化源码优先，PDF 才 OCR）**，**② 基于该语料、每条引用都可核验的结构化综述**。

本 skill 只做**编排**：真正的检索、下载、OCR、入库都**复用现有 skill 与 MCP 工具**（映射见 [references/tool-map.md](references/tool-map.md)）。你的职责是把它们串成这条回路——

> **规划 → 接地检索 → 引用滚雪球 → 概念矩阵 → 反思迭代 → 接地综合**

五个贯穿始终的 leading word：**候选池**（唯一真相源）、**接地**（引用只能来自候选池里真实检索到的记录）、**滚雪球**（沿引用图扩覆盖）、**概念矩阵**（论文 × 概念，写作只看它）、**饱和**（新一轮几乎无新增即停）。

## 候选池与接地（贯穿全程的硬约束）

所有检索到的文献都进**候选池** `pool.json`，由自带脚本 `scripts/litpool.py` 确定性维护（去重、出处台账、筛选标签、获取状态、矩阵/清单导出、引用核验）。标准调用：

```powershell
uv run --no-project python "${CLAUDE_SKILL_DIR}/scripts/litpool.py" <子命令> --pool "<工作目录>/pool.json" <参数>
```

脚本纯标准库、零依赖、跨平台；子命令速览见 [references/tool-map.md](references/tool-map.md#litpool) 或 `litpool.py <子命令> -h`。

**接地铁律（正向表述，始终生效）：**
- 综述里每条引用写成 `[@id]`，且该 `id` 必须是候选池中一个 **included 且已获取全文（`acquisition=acquired`）** 的条目——池只装真实检索到、带真实 DOI/URL 的记录。standard/deep 的正式报告在阶段 7 由 `litpool.py check --require-fulltext` 强制：孤儿引用**或非全文引用**即失败。
- **报告必须基于全文撰写，不得只凭摘要**：仅有摘要（`abstract-only`）或未获取全文的条目**不得作为报告引用**——它们进 `unacquired.md` 与综述"覆盖局限"作缺口说明，绝不作论据。
- 每条综合判断都挂 **来源定位**（概念矩阵单元格的 原句 + 章节/页），且原句来自**全文**。
- 已获取全文中查无此据时，写"未在已获取全文中找到"，而非凭记忆或摘要补全。
- （`quick` 速览是**摘要级例外**：不下载全文、产物明标"基于摘要的速览、非全文接地报告"，不适用本条全文强制；见「模式」。）

## 模式

开工前先定档（细则与伸缩规则见 [references/modes.md](references/modes.md)）：

- **quick 速览** — 阶段 0(轻)→1→2→短综合 + 阅读清单。不滚雪球、不下载/OCR；产物是**摘要级速览**（明标"基于摘要、非全文接地报告"），不受"报告须全文接地"约束。要正式的全文接地综述用 standard/deep。
- **standard 标准（默认）** — 阶段 0→7 全流程，滚雪球 1 轮，下载 + OCR + 概念矩阵 + 主题综述。
- **deep 深研** — 多轮滚雪球至饱和；需要 PRISMA/meta 级严谨时把系统性综述**交给 `deep-research`**（不在此重复）。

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

该目录内含 `pool.json`、`pdfs/`（下载的 PDF）、`ocr/`（结构化全文 + OCR 全文）及最终产物（`review.md`、`reading-list.md`、`unacquired.md`、`matrix.md`）——**下载内容与调研报告都落在这个项目子目录下**。后续所有 `litpool.py` 调用都用 `--pool "<工作目录>/pool.json"`。用户要求归档时才在阶段 7 走 `--archive`。

## 工作流（严格按阶段顺序；每阶段满足**完成判据**才前进，gate 失败即停并报告）

### 阶段 0 · 立题与协议
- 与用户把模糊主题澄清成：**聚焦问题 + 3–5 个子问题 + 概念（矩阵初始列）+ 纳入/排除标准 + 预算(max_sources / max_snowball_iterations / max_queries) + 模式**。可用 `mcp__deepseek_search__research` 快速摸清主题边界与术语。（装了 wos-research 时，可选做 **WoS 摸底 · 触点 A**：先征询再触发，见 [WoS 强化检索](#wos-boost)。）
- 把这份 mini-protocol 用 `litpool.py init --topic "..." --protocol-json '{...}'` 写入候选池（字段见 [schemas/pool.schema.json](schemas/pool.schema.json)）。
- **Gate（standard/deep）**：把协议回显给用户，确认范围后再检索。
- **完成判据**：`pool.json` 已建，协议含 聚焦问题 + ≥3 子问题 + ≥2 概念列 + 纳入标准 + 预算。

### 阶段 1 · 种子检索
- 逐个子问题设计 2–5 条查询，跨库取**多样化**种子集：OpenAlex（`scansci_pdf_search`）+ Semantic Scholar（`search_semantic_scholar`）；灰文献/工程主题可加 `mcp__deepseek_search__research`。精确调用见 [references/tool-map.md](references/tool-map.md)。触点 A 的 WoS 分级种子（若已跑）在此 `--via wos` 入池并映射筛选标签（见 [WoS 强化检索](#wos-boost)）。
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

### 阶段 4 · 获取全文（源码优先；仅 PDF 兜底才 OCR；核心交付①；quick 模式跳过）
对**最终 included 集**逐篇拿到**尽可能高保真的全文**——**优先结构化源码（JATS XML / 全文 HTML），只有落到 PDF 才 OCR**（优先级与精确命令见 [references/tool-map.md](references/tool-map.md)）。
> **为什么这样排序**：paper-fetch 对多数 publisher 返回的是**解析自 JATS/全文 XML 或全文 HTML（含浏览器渲染 DOM）的干净 Markdown**——结构、章节、（XML 里的）公式都在，保真度高于任何 PDF 抽取。解码乱码、分栏错序、**公式损坏**主要出在 **PDF 文本抽取**（PyMuPDF 按视觉版面走）。故：**能拿到源码就用源码；PDF 才是需要 MinerU OCR 补救的那一档。**
1. **消歧 + 探可得性** — `paper-fetch` 的 `resolve_paper`→`has_fulltext`。
2. **取结构化全文（首选）** — `paper-fetch` `fetch_paper`（`modes=['markdown']`，`save_markdown=true` 落 `ocr/`）。看返回的 **source/provenance 与 `content_kind`**（source 命名见 `resource://paper-fetch/provider-catalog`）：
   - 命中 **`*_xml`（JATS）、`*_html`、或浏览器渲染源（`*_browser`/science/pnas 等）** 且 `content_kind=fulltext` → **直接采用其 Markdown 作权威全文，不 OCR**。
   - 命中 **`*_pdf`**（paper-fetch 落到了自己的 PDF 兜底）、或只 `abstract_only`/`metadata_only`、或 fetch 失败 → 进第 3 步。
   - 判不清来源时，以能否拿到 `content_kind=fulltext` 的结构化 Markdown 为准：拿到即用；否则走第 3 步。
3. **PDF 兜底 + OCR（唯一触发 OCR 的一档）** — 用 `scansci-pdf` 下真 PDF 到 `<工作目录>/pdfs/`（付费墙走 `vpnsci_*`），再用 `mineru-ocr` 的 `ocr.py "<pdf>" --output "<工作目录>/ocr/<id>.md"`（**显式指定输出到 `ocr/`**，结果落在 `<工作目录>/ocr/<id>/<id>.md`；`<id>` 用池中 citekey，公式/表格识别默认开）——MinerU 版面还原比 PyMuPDF 抽取干净。这份 OCR Markdown 作权威全文。
   - **无 `MINERU_API_KEY` 或 PDF 下不到** → 退回 paper-fetch 的 PDF 兜底 Markdown / PDF 文本层（标注质量），并提示"配置 `MINERU_API_KEY` 可得更干净的 PDF 全文"；仍不行 → abstract-only（优雅降级、不报错）。
- 每篇 `litpool.py setpath --status acquired|abstract-only|failed --pdf ... --ocr ...`；失败记 `--reason paywall|no-fulltext|ocr-failed`。**`--ocr` 只在走了第 3 步 OCR 时填**。
- **成本注记**：OCR **只在 PDF 兜底这一档**触发、只在 standard/deep；拿到 XML/HTML 源码的论文**不 OCR**（省 MinerU 配额、也更保真）。quick 档整档跳过阶段 4。
- **绝不静默丢弃**：全部处理完后 `litpool.py unacquired --out "<工作目录>/unacquired.md"`，把"纳入但未获取"的文献连同失败原因 + 手动下载建议导出成清单。
- **完成判据**：每个 included 条目要么 acquired（全文，优先结构化源码；PDF 档带 OCR），要么 abstract-only/failed 且已进 `unacquired.md`（仅摘要/未获取者不可作报告引用，只作覆盖局限）。

### 阶段 5 · 证据抽取进概念矩阵（核心接地层；quick 模式简化为摘要级）
- **只从 `acquisition=acquired` 的全文/OCR 抽证据**（abstract-only 条目不进矩阵作论据）：`litpool.py setcell --id <id> --concept <列> --claim "<该文在此维度的说法>" --quote "<全文原句>" --locator "<§/页>"`。
- 需要新概念列时直接新增 concept 名即可（矩阵会自动扩列）。
- 导出 `litpool.py matrix --out "<工作目录>/matrix.md"`。**写作阶段只看这张矩阵**，不回头凭记忆。
- **完成判据**：included 集在协议概念列上关键单元格已填且带 locator；无"关键列全空"的覆盖漏洞。

### 阶段 6 · 综合与反思
- **逐列（按概念）横读**矩阵，写分主题综合；标出 共识 / 冲突 / 趋势 / **缺口**。
- **反思**：是否有范围内、预算内的实质缺口或未加入新概念的空列？有则带新查询**回到阶段 1/3**再滚一轮；无则收口。
- **（触点 C · 可选）** 若 `stats` 标出 GAP 子问题 / 矩阵空列，可对这些**具体缺口**发定向 WoS 检索（先征询；深度按场景自适应）——补缺之外，其 Q 可作**可辩护的饱和证据**写进阶段 7 的"覆盖局限"，命中 `--via wos` 入池，见 [WoS 强化检索](#wos-boost)。
- **完成判据**：无新的、在范围内的实质缺口（概念饱和），或预算到顶。

### 阶段 7 · 打包 / 核验 / 可选归档（核心交付②）
- 按 [templates/review-report.md](templates/review-report.md) 写 `review.md`，引用一律 `[@id]`；按 [templates/reading-list.md](templates/reading-list.md) 用 `litpool.py readinglist --out reading-list.md` 出注释书目。
- **接地核验（gate）**：standard/deep 跑 `litpool.py check --review "<工作目录>/review.md" --require-fulltext` 必须通过（**零孤儿引用 + 零非全文引用**）；不通过就改引用（只有摘要的换成已获取全文的、或先补到全文），别改判据。（quick 用不带 `--require-fulltext` 的 `check`。）
- 在综述末尾把 **未闭合缺口** 与 **`unacquired.md`** 一并作为"覆盖局限"显式列出。
- **归档（仅当用户要求 `--archive`）**：对每篇 acquired 文献调 `literature-ingest` 入 Zotero + 生成 Obsidian 文献笔记，再用 `obsidian-vault` 以 wikilink/index 组织。
- **完成判据**：`check --require-fulltext`（standard/deep）通过；`review.md` + `reading-list.md` + `unacquired.md` + 语料齐备；（若归档）Zotero/Obsidian 已落地。

## 完成判定
- 走到阶段 7 且 `litpool.py check --require-fulltext`（standard/deep）通过、三份产物 + 语料齐备，即视为本次调研结束。
- 任一 gate 失败：停在该阶段，直接给结构化报告——卡在哪、为什么、下一步（含 `unacquired.md` 里可手动补的文献）。
