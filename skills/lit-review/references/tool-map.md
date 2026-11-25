# 工具地图 — 能力 → 复用对象 + 精确调用

**复用优先级**：检索 / 下载 / 引用图谱 / OCR 这些"引擎"直接调 **MCP 工具或脚本**（快、不撑上下文）；入库 / 组织 / 重型系统性综述这些"带自己流程的重活"**作为 skill 调用**（`Skill` 工具或按其协议）。

> 调用约定：下文的 `uv run --no-project python "${SKILLS_ROOT}/<skill>/..."` 都可用 `rs run <skill> <script>` 等价替换——后者走该 skill 的 venv 并注入依赖根环境变量，更适合固定复现；未设置 `${SKILLS_ROOT}` 时请先 export 或改用 `rs run`。

> 环境注记：`WebSearch`/`WebFetch` 可能被网关拦截；联网检索用 `mcp__deepseek_search__research`。学术检索主用 OpenAlex / Semantic Scholar / 引用图谱 MCP。

## 阶段 -1 · 能力预检（preflight → capability snapshot）
外部能力（WoS 检索 / MinerU OCR）开跑前，跑其 `scripts/preflight.py --json-only` 落快照——**唯一检测入口**，不自读 `.env`/环境变量/枚举 Python：
```powershell
# MinerU（standard/deep 都要，供 PDF 兜底 OCR）
uv run --no-project python "${SKILLS_ROOT}/mineru-ocr/scripts/preflight.py" --json-only > "<wd>/preflight/mineru-ocr.json"
# WoS（仅计划用 WoS 时；在你选定的 3.11/3.12 wos 解释器下跑）
python "${SKILLS_ROOT}/wos-research/scripts/preflight.py" --json-only > "<wd>/preflight/wos-research.json"
# 并入 run-manifest（source=preflight，禁手写 true/false）
uv run --no-project python "${SKILL_DIR}/scripts/litpool.py" manifest --pool "<wd>/pool.json" --import-snapshot "mineru-ocr=<wd>/preflight/mineru-ocr.json"
```
读快照 `status / capabilities / runtime.resolved_command_prefix` 决策：`available`→启用；`degraded`→按 `capabilities` 降级（wos 缺 SPECTER2 → `relevance.py --no-sem` BM25-only）；`unavailable`→预定 fallback + 记 `run-manifest.fallbacks_triggered`。**每种能力每 run 只预检一次**，抽取子代理复用同一快照、不重跑。

## 阶段 1 · 种子检索
| 用途 | 工具 | 关键参数 |
| --- | --- | --- |
| 关键词学术检索（OpenAlex） | `mcp__scansci-pdf__scansci_pdf_search` | `query`, `limit`, `year_from/to`, `sort=cited_by_count\|publication_date` |
| 关键词学术检索（Semantic Scholar） | `mcp__zotero__search_semantic_scholar` | `query`, `year`, `min_citations`, `open_access`, `check_library=true` |
| 主题摸底 / 灰文献 / 术语 | `mcp__deepseek_search__research` | `question`, `max_search_uses` |
| 查本地 Zotero 是否已有 | `mcp__zotero__search` | `query`, `fulltext`, `itemtype` |

入池：把结果整理成 JSON 数组（字段 `title/authors/year/venue/doi/arxiv/url/abstract/sub_questions`），
```powershell
uv run --no-project python "${SKILL_DIR}/scripts/litpool.py" add --pool "<wd>/pool.json" --json results.json --via query --detail "openalex:<查询>"
```

## <a id="wos"></a>WoS 强化检索（可选增强 · wos-research skill）

需装 `wos-research`（`WOS_API_KEY` + SPECTER2 + Python 3.11/3.12）；缺则跳过、回落默认发现层。触点 A/B/C 与档位见 [SKILL.md「WoS 强化检索」](../SKILL.md#wos-boost)。**先征询再触发**（WoS Starter 5000 req/day）。

wos-research 在自己的工作目录 `wos-research-<slug>/` 跑检索（轻量摸底可只跑其 `wos_search.py` + `relevance.py`，重量审计走整套 skill），产出一份分级记录 JSON（含 `title/authors/year/doi/abstract/relevance_score/times_cited`）后，import 进本池并映射筛选标签：

```powershell
# 1) import：一律 --via wos（一等来源，便于审计各臂贡献），具体 query/轮次进 --detail
uv run --no-project python "${SKILL_DIR}/scripts/litpool.py" add --pool "<wd>/pool.json" --json wos_results.json --via wos --detail "wos:<档位>:<TS=query>"
# 2) 据相关性分映射本池标签（τ = wos 档位阈值：quick .50 / standard .60 / deep .65）
#    relevance_score ≥ τ → included；否则 maybe/excluded；times_cited → 质量档
uv run --no-project python "${SKILL_DIR}/scripts/litpool.py" tag --pool "<wd>/pool.json" --id <id> --relevance included --quality <high|med|low>
```

- **信号映射（不扩 entries schema）**：`relevance_score≥τ→relevance`、`times_cited→quality` 在 import 时一次性映射；连续分/精确引用数**不落本池**，权威副本留在 `wos-research-<slug>/` 的 `pool.json` + `quality.md`，靠 `via=wos` + `detail` 可回溯。
- **去重**：带 DOI 的 WoS 记录经 `add` 与既有 OpenAlex/S2 条目正确合并（追加 provenance，不重复）；有 UT 无 DOI 者按标题去重。

## 阶段 3 · 引用滚雪球（需 DOI）
| 方向 | 工具 | 说明 |
| --- | --- | --- |
| 后向（它引用了谁） | `mcp__zotero__get_references` | `doi`, `min_citations`, `check_library=true` |
| 前向（谁引用了它） | `mcp__zotero__get_citations` | `doi`, `limit` |
| 相似（SPECTER2 语义近邻） | `mcp__zotero__find_related` | `doi`, `limit` |

入池标出处：`litpool.py add ... --via backward|forward|similar --detail "from <种子id>"`。
每轮后 `litpool.py stats` 看新增；新增≈0 即**饱和**。

## 阶段 4 · 获取全文（源码优先；仅 PDF 兜底才 OCR）
**排序理由**：paper-fetch 对多数 publisher 返回**解析自 JATS/全文 XML 或全文 HTML（含浏览器渲染 DOM）的干净 Markdown**，保真度高于任何 PDF 抽取；解码/分栏/公式问题主要出在 **PDF 抽取**（PyMuPDF）。故能拿源码就用源码，PDF 才需 OCR 补救。仅 standard/deep 执行。

> **扇出执行（委托 evidence-extraction · 上下文防火墙）**：长综述里下面 1–3 步 + v2 证据抽取**由每篇一个抽取子代理并行执行**（契约见 [`${SKILLS_ROOT}/evidence-extraction/references/extraction-subagent.md`](../../evidence-extraction/references/extraction-subagent.md)），全文只进子代理上下文、写进 `<wd>/extract/<id>.json`（v2 sidecar）；归约前主控跑 `evidence.py validate` 把关，再 `litpool.py ingest` 单写者归约并吐 `evidence/evidence-ledger.jsonl`。下面命令即子代理内部所用。

1. **消歧 + 探可得性** — paper-fetch MCP：`mcp__paper-fetch__resolve_paper`（`query` 或 `title/authors/year`）；`mcp__paper-fetch__has_fulltext`（`query`）；多篇分诊 `mcp__paper-fetch__batch_check`（`queries`, `concurrency`）。
2. **取结构化全文（首选）** — `mcp__paper-fetch__fetch_paper`（`query`=DOI/URL，`modes=['markdown']`，`save_markdown=true` 落 `ocr/`）。据返回的 **source/provenance 与 `content_kind`** 判定（source 命名见 `resource://paper-fetch/provider-catalog`）：
   - **`*_xml`（elsevier/plos/frontiers/copernicus）、`*_html`（springer/oxford/ieee/arxiv-html…）、浏览器渲染源（wiley/science/pnas/mdpi/acs/iop/aip/annualreviews/royalsociety/ams）** 且 `content_kind=fulltext` → **直接采用其 Markdown，不 OCR**。
   - 命中 **`*_pdf`**、或只 `abstract_only`/`metadata_only`、或失败 → 进第 3 步。判不清来源时以"是否拿到 `content_kind=fulltext` 结构化 Markdown"为准。
3. **PDF 兜底 + OCR（唯一触发 OCR 的一档）**：
   - 下真 PDF：`mcp__scansci-pdf__scansci_pdf_download`（`identifier`=DOI/arXiv, `output_dir="<wd>/pdfs"`）；批量 `..._batch_download`；付费墙先 `..._vpnsci_set_school` + `..._vpnsci_login`，`use_vpnsci=true`。
   - OCR（**`--output` 显式落到 `ocr/`**，别用默认的"落在 PDF 旁"）——命令前缀取自阶段 -1 的 mineru 快照 `runtime.resolved_command_prefix`（有 uv 即下式）：
     ```powershell
     uv run --no-project --with requests python "${SKILLS_ROOT}/mineru-ocr/ocr.py" "<pdf 绝对路径>" --language <en|ch> --output "<wd>/ocr/<id>.md"
     ```
     结果落在 `<wd>/ocr/<id>/<id>.md`（+ `images/`）→ 权威全文（`<id>` 用池中 citekey）。token 由 `ocr.py` 自行解析注入子进程环境，绝不写进命令行/日志。
   - **OCR 能力看快照、不自探**：mineru 快照 `status=available`（`capabilities.ocr=true`）才 OCR；`status=unavailable`（缺 key/依赖，已由阶段 -1 preflight 判定）→ **不再探测 key**，走预定 fallback：paper-fetch 的 PDF 兜底 Markdown / PDF 文本层（标质量）→ 仍不行则 abstract-only（优雅降级），并记 `run-manifest.fallbacks_triggered`。

登记（小集内联时）：`litpool.py setpath --id <id> --status acquired|abstract-only|failed --pdf "<路径>" --ocr "<路径>"`（`--ocr` 仅第 3 步 OCR 时填）`[--reason paywall|no-fulltext|ocr-failed]`。
归约（扇出后主控跑，fail-closed 闸序）：
```powershell
# 1) 校验 v2 sidecar（非零即停、别 ingest）
uv run --no-project python "${SKILLS_ROOT}/evidence-extraction/scripts/evidence.py" validate --dir "<wd>/extract" --concepts "<协议概念列;分号>"
# 2) 单写者归约：落 pool 紧凑投影 + 吐 evidence-ledger.jsonl
uv run --no-project python "${SKILL_DIR}/scripts/litpool.py" ingest --pool "<wd>/pool.json" --dir "<wd>/extract"
# 3) 导矩阵（可加 --view evidence 出证据视图）+ 未获取清单
uv run --no-project python "${SKILL_DIR}/scripts/litpool.py" matrix --pool "<wd>/pool.json" --out "<wd>/matrix.md"
uv run --no-project python "${SKILL_DIR}/scripts/litpool.py" unacquired --pool "<wd>/pool.json" --out "<wd>/unacquired.md"
```

## 阶段 6–7 · 综合 / 计划 / 写作 / 双审计（质量链兄弟 skill）

| 用途 | 复用对象 | 调用 |
| --- | --- | --- |
| 证据 → 论点账本 + 论证图/矩阵 + dossier | **`literature-synthesis`** | 综合子代理写 `synthesis/{claim-ledger,argument-map}.json`（ledger 含 warrant/claim_relations/terminology，argmap 含有值 `matrix`）；闸 `synth.py check --claims ... --ledger "<wd>/evidence/evidence-ledger.jsonl" --pool ... [--argmap ...]`；`synth.py dossier ...` 装配 `review-dossier.json`（投影 warrants/claim_relations/terminology/reader_model/comparison.cells/sota_evidence_class**/writing_pipeline**）。脚本在 `${SKILLS_ROOT}/literature-synthesis/scripts/synth.py`。 |
| dossier → **主叙事选择**（仅 selection_v1） | **`review-writer`**(narrative-planner) | narrative-planner 子代理只读 `review-dossier.json` 产 `writing/narrative-plan.json`（100% claim 去向 + 3–6 核心论证 + 比较拆分）；闸走 `plan.py check`(selection 分支) → `writing/narrative-plan-check.json` + `narrative-metrics.json`。契约 `${SKILLS_ROOT}/review-writer/references/narrative-planner.md`。 |
| dossier → 篇章计划（**先 plan**） | **`review-writer`**(plan) | PLAN 子代理只读 `review-dossier.json` 写 `writing/{reader-brief,message-map,text-plan,terminology-map}.json`（selection_v1 由 narrative-plan 派生）；闸 `plan.py check --dossier "<wd>/synthesis/review-dossier.json"`（自动按 `dossier.writing_pipeline.narrative_planning` 选 legacy/selection_v1 分支）。脚本在 `${SKILLS_ROOT}/review-writer/scripts/plan.py`。 |
| text-plan → **概念结构**（仅 conceptual_v1） | **`review-writer`**(conceptual-structure-planner) | 子代理只读 `review-dossier.json` + `writing/text-plan.json`，按 `${SKILLS_ROOT}/review-writer/references/conceptual-structure-planner.md` 产 `writing/conceptual-architecture.json`（logic_shape + concept-level 轴 + method routes + signal plan）；闸 `conceptual.py check --dossier "<wd>/synthesis/review-dossier.json" --architecture "<wd>/writing/conceptual-architecture.json" --text-plan "<wd>/writing/text-plan.json"` → `writing/conceptual-architecture-check.json`（fail-closed）。脚本在 `${SKILLS_ROOT}/review-writer/scripts/conceptual.py`。 |
| 计划 → **语义提纲闸**（仅 selection_v1） | **`readability-auditor`**(semantic-outline-reviewer) | 独立子代理（fresh context、只读计划不读 draft）按 `${SKILLS_ROOT}/readability-auditor/references/semantic-outline-reviewer.md` 产 `writing/semantic-outline-audit.json`；闸 `plan.py outline-gate --plan-check "<wd>/writing/narrative-plan-check.json" --semantic "<wd>/writing/semantic-outline-audit.json"` → `writing/outline-gate.json`（plan-check pass + 语义零 high 才准 draft）。 |
| 计划 → 成稿 | **`review-writer`**(draft) | DRAFT 子代理读 `review-dossier.json` + `writing/text-plan.json` + `${SKILLS_ROOT}/review-writer/templates/<review_type>.md`（SOTA 按 `header.sota_evidence_class` 选子型）→ `drafts/review-v1.md`（带 `<!-- @claim -->` 标记）。 |
| 草稿 → **事实**审计裁决 | **`review-auditor`** | 独立审计子代理写 `audit/claim-evidence-audit.json`；`audit.py gate --draft ... --claims ... --ledger ... --pool ... --subagent ...`（fail-closed）。脚本在 `${SKILLS_ROOT}/review-auditor/scripts/audit.py`。 |
| 草稿 → **可读性**审计裁决 | **`readability-auditor`** | 独立可读性子代理写 `audit/readability-semantic-audit.json`；`readability.py gate --draft ... --text-plan "<wd>/writing/text-plan.json" --dossier "<wd>/synthesis/review-dossier.json" --subagent ...`（fail-closed；v2 复审加 `--baseline "<wd>/drafts/review-v1.md"`；**selection_v1 加** `--narrative-plan "<wd>/writing/narrative-plan.json" --message-map "<wd>/writing/message-map.json"` 审计信息去向兑现；**conceptual_v1 加** `--conceptual-architecture "<wd>/writing/conceptual-architecture.json"` 审 reader-map/枚举信号/caveat 顺序是否兑现）。脚本在 `${SKILLS_ROOT}/readability-auditor/scripts/readability.py`。 |
| 两审计 → worklist → 受约束修订 | **`review-writer`**(revise) | `plan.py combine --factual "<wd>/audit/audit.json" --readability "<wd>/audit/readability-audit.json"` → `writing/combined-violations.json`；REVISE 子代理据它改一次 → `review-v2.md` + `writing/revision-log.json`；`plan.py revlog --revlog ... --violations ...` 校验。 |
| 逻辑+散文编辑建议层（**Fast Track 可选，非闸**） | `readability-auditor`(global-logic-reviewer) ∥ **`prose-editor`** | 仅 `meta.protocol.writing_pipeline.readability_pipeline == "external_fastpath"` 时起两个只读诊断子代理：global-logic-reviewer 按 `${SKILLS_ROOT}/readability-auditor/references/global-logic-reviewer.md` 产 `writing/global-edit-plan.json`（≤5 全局）；prose-editor 按 `${SKILLS_ROOT}/prose-editor/SKILL.md` 产 `writing/prose-review.json`（≤20 句级）。建议**不进** `combined-violations.json` / `revision-log` 必填项；writer 按优先级选择性采纳（记录 `writing/edit-log.json`）。 |
| **双闸** → 干净成品 | **`review-auditor`** | 两闸都 pass 才 `audit.py strip --draft "<wd>/drafts/review-v2.md" --audit "<wd>/audit/audit.json" --readability "<wd>/audit/readability-audit.json" --out "<wd>/review.md"`。 |
| 发布面检查（strip 后最后一步；fastpath 必跑） | **`readability-auditor`**(surface) | `readability.py surface --review "<wd>/review.md" --dossier "<wd>/synthesis/review-dossier.json"` → `audit/surface-check.json`（黑名单/残留 marker/写作指引/标题跳级/宽表/摘要缺失；强规则 high 即拦，失败只重 strip+surface、不重跑已 pass 的双闸）。 |

> **独立性**：事实审计与可读性审计子代理均由**主控另起**、全新上下文、只按路径拿 draft + 计划 + dossier + 规则，**不继承写作者思维链**（升级文档 §4.2；两审计优化目标不同、并行）。

## 阶段 7 · 归档（仅 `--archive`；作为 skill 调用）
| 用途 | 复用 skill | 调用 |
| --- | --- | --- |
| 每篇 acquired 文献入 Zotero + 生成 Obsidian 文献笔记 | **`literature-ingest`** | `Skill` 工具调用，传 PDF 路径（+ `--ocr` 指 OCR 文件夹）。它内部有查重/写脚本/幂等协议，按其阶段走。 |
| 以 wikilink / index note 组织成知识网 | **`obsidian-vault`** | `Skill` 工具调用。 |

## deep 模式 · 系统性综述兜底
需要 PRISMA / meta 分析 / 偏倚风险等重型严谨度时，把系统性综述**交给** `deep-research`（`Skill` 工具，选其 `systematic-review` 或 `lit-review` 模式），把本 skill 已建的候选池 / 概念矩阵作为输入交接，不在此重复实现。

---

## <a id="litpool"></a>litpool.py 子命令速览
脚本纯标准库、零依赖。统一前缀：`uv run --no-project python "${SKILL_DIR}/scripts/litpool.py" <cmd> --pool "<wd>/pool.json"`。

| 子命令 | 作用 | 关键参数 |
| --- | --- | --- |
| `init` | 建池 + 写协议 | `--topic`, `--protocol-json '{...}'`（inline/文件/`-`），`--force` |
| `add` | 入池（去重 by DOI/arXiv/归一化标题 + 记 provenance）；输出 new/merged 计数=饱和信号 | 单条用 `--title/--authors(分号);/--year/--doi/--arxiv/--url/--abstract/--subq`；批量 `--json`；`--via query\|seed\|backward\|forward\|similar\|manual`，`--detail` |
| `tag` | 筛选与质量 | `--id`, `--relevance unscreened\|maybe\|included\|excluded`, `--quality high\|med\|low`, `--reason <一词>` |
| `setpath` | 获取状态 + 路径 | `--id`, `--status pending\|acquired\|failed\|abstract-only`, `--pdf`, `--ocr`, `--reason` |
| `setcell` | 填概念矩阵单元格 | `--id`, `--concept`, `--claim`, `--quote`, `--locator` |
| `ingest` | **单写者归约**：把 `<wd>/extract/*.json` sidecar 一次性落库——v2 证据单元列表**投影**成紧凑池单元格 + 吐 `evidence/evidence-ledger.jsonl`；v1 dict 单元格照旧兼容（key-merge、校验畸形、幂等） | `--dir`（默认 `<pool 目录>/extract`）、`--json`、`--strict` |
| `matrix` | 导出概念矩阵(MD)；`--view evidence` 出逐证据单元视图（读 evidence-ledger） | `--out`, `--view default\|evidence` |
| `readinglist` | 导出注释书目(MD) | `--out` |
| `unacquired` | 导出"纳入但未获取"清单 + 原因 + 手动建议 | `--out` |
| `check` | 核验综述每个 `[@id]` 命中 included 条目；`--require-fulltext` 追加要求其全文已获取（`acquisition=acquired`，非全文引用即失败）；有问题非零退出 | `--review <文件/`-`/内联>`；正式报告加 `--require-fulltext` |
| `stats` | 计数 + 每子问题覆盖（GAP 标记） | — |
| `list` | 列条目 | `--relevance`, `--acquisition` |
| `manifest` | 写/更新 `run-manifest.json`（可观测性：mode/review_type/skill commit/工具可得性/gate 退出码/fallback） | `--init`, `--finalize`, `--json`, `--import-snapshot "SKILL=PATH"`（导入 preflight 快照到 `tool_availability`）, `--gate "name:code"`, `--fallback "text"` |

引用写法约定：综述正文中的引用一律写作 `[@<id>]`（`check` 正则据此提取）。
