---
name: lit-review
description: 端到端文献调研编排入口——把一个主题做成"下载+OCR 的真实文献语料 + 引用可核验的结构化综述"，复用现有检索/下载/OCR/入库 skill，按 规划→接地检索→引用滚雪球→概念矩阵→反思迭代 的回路推进。Use when the user wants 文献调研 / 文献综述 / 文献回顾 / 研究现状梳理, or a literature review that surveys and synthesizes multiple papers on a topic. 单篇已知论文 → 用 paper-fetch-skill；重型 PRISMA/meta 系统性综述 → 交给 deep-research。
---

# lit-review

把一个研究主题，做成两个一等交付物：**① 经下载 + OCR 的真实文献语料**，**② 基于该语料、每条引用都可核验的结构化综述**。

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
- 综述里每条引用写成 `[@id]`，且该 `id` 必须是候选池中一个 **included** 条目——池只装真实检索到、带真实 DOI/URL 的记录。阶段 7 由 `litpool.py check` 强制，出现孤儿引用即失败。
- 每条综合判断都挂 **来源定位**（概念矩阵单元格的 原句 + 章节/页）。
- 已获取语料中查无此据时，写"未在已获取文献中找到"，而非凭记忆补全。
- 仅有摘要（未获取全文）的条目，至多按 `locator: 摘要` 引用，不据其编造全文细节。

## 模式

开工前先定档（细则与伸缩规则见 [references/modes.md](references/modes.md)）：

- **quick 速览** — 阶段 0(轻)→1→2→短综合 + 阅读清单。不滚雪球、不下载/OCR。
- **standard 标准（默认）** — 阶段 0→7 全流程，滚雪球 1 轮，下载 + OCR + 概念矩阵 + 主题综述。
- **deep 深研** — 多轮滚雪球至饱和；需要 PRISMA/meta 级严谨时把系统性综述**交给 `deep-research`**（不在此重复）。

## 工作目录

在当前工作区建一个 `lit-review-<主题短横线slug>/`，内含 `pool.json`、`pdfs/`、`ocr/` 及最终产物（`review.md`、`reading-list.md`、`unacquired.md`、`matrix.md`）。后续所有 `litpool.py` 调用都用 `--pool "<该目录>/pool.json"`。落地位置默认在此工作区；用户要求归档时才在阶段 7 走 `--archive`。

## 工作流（严格按阶段顺序；每阶段满足**完成判据**才前进，gate 失败即停并报告）

### 阶段 0 · 立题与协议
- 与用户把模糊主题澄清成：**聚焦问题 + 3–5 个子问题 + 概念（矩阵初始列）+ 纳入/排除标准 + 预算(max_sources / max_snowball_iterations / max_queries) + 模式**。可用 `mcp__deepseek_search__research` 快速摸清主题边界与术语。
- 把这份 mini-protocol 用 `litpool.py init --topic "..." --protocol-json '{...}'` 写入候选池（字段见 [schemas/pool.schema.json](schemas/pool.schema.json)）。
- **Gate（standard/deep）**：把协议回显给用户，确认范围后再检索。
- **完成判据**：`pool.json` 已建，协议含 聚焦问题 + ≥3 子问题 + ≥2 概念列 + 纳入标准 + 预算。

### 阶段 1 · 种子检索
- 逐个子问题设计 2–5 条查询，跨库取**多样化**种子集：OpenAlex（`scansci_pdf_search`）+ Semantic Scholar（`search_semantic_scholar`）；灰文献/工程主题可加 `mcp__deepseek_search__research`。精确调用见 [references/tool-map.md](references/tool-map.md)。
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
- **完成判据**：最近一轮无新增 included（饱和），或预算到顶——两者先到即停。

### 阶段 4 · 获取全文 + OCR（核心交付①；quick 模式跳过）
对**最终 included 集**逐篇拿到可读全文（优先级与精确命令见 [references/tool-map.md](references/tool-map.md)）：
1. 先 `paper-fetch`（`resolve_paper`→`has_fulltext`→`fetch_paper`）把正文抓进上下文；
2. 抓不到则 `scansci-pdf` 下 PDF 到 `pdfs/`（付费墙走 `vpnsci_*`）；
3. 扫描件/图像 PDF → `mineru-ocr` 的 `ocr.py` 转 Markdown 到 `ocr/`。
- 每篇 `litpool.py setpath --status acquired|abstract-only|failed --pdf ... --ocr ...`；失败记 `--reason paywall|no-fulltext|ocr-failed`。
- **绝不静默丢弃**：全部处理完后 `litpool.py unacquired --out "<工作目录>/unacquired.md"`，把"纳入但未获取"的文献连同失败原因 + 手动下载建议导出成清单。
- **完成判据**：每个 included 条目要么 acquired/abstract-only，要么 failed 且已进 `unacquired.md`。

### 阶段 5 · 证据抽取进概念矩阵（核心接地层；quick 模式简化为摘要级）
- 读每篇已获取的全文/OCR，就**每个概念**抽一条证据：`litpool.py setcell --id <id> --concept <列> --claim "<该文在此维度的说法>" --quote "<原句>" --locator "<§/页/摘要>"`。
- 需要新概念列时直接新增 concept 名即可（矩阵会自动扩列）。
- 导出 `litpool.py matrix --out "<工作目录>/matrix.md"`。**写作阶段只看这张矩阵**，不回头凭记忆。
- **完成判据**：included 集在协议概念列上关键单元格已填且带 locator；无"关键列全空"的覆盖漏洞。

### 阶段 6 · 综合与反思
- **逐列（按概念）横读**矩阵，写分主题综合；标出 共识 / 冲突 / 趋势 / **缺口**。
- **反思**：是否有范围内、预算内的实质缺口或未加入新概念的空列？有则带新查询**回到阶段 1/3**再滚一轮；无则收口。
- **完成判据**：无新的、在范围内的实质缺口（概念饱和），或预算到顶。

### 阶段 7 · 打包 / 核验 / 可选归档（核心交付②）
- 按 [templates/review-report.md](templates/review-report.md) 写 `review.md`，引用一律 `[@id]`；按 [templates/reading-list.md](templates/reading-list.md) 用 `litpool.py readinglist --out reading-list.md` 出注释书目。
- **接地核验（gate）**：`litpool.py check --review "<工作目录>/review.md"` 必须通过（零孤儿引用）；不通过就改引用，别改判据。
- 在综述末尾把 **未闭合缺口** 与 **`unacquired.md`** 一并作为"覆盖局限"显式列出。
- **归档（仅当用户要求 `--archive`）**：对每篇 acquired 文献调 `literature-ingest` 入 Zotero + 生成 Obsidian 文献笔记，再用 `obsidian-vault` 以 wikilink/index 组织。
- **完成判据**：`check` 通过；`review.md` + `reading-list.md` + `unacquired.md` + 语料齐备；（若归档）Zotero/Obsidian 已落地。

## 完成判定
- 走到阶段 7 且 `litpool.py check` 通过、三份产物 + 语料齐备，即视为本次调研结束。
- 任一 gate 失败：停在该阶段，直接给结构化报告——卡在哪、为什么、下一步（含 `unacquired.md` 里可手动补的文献）。
