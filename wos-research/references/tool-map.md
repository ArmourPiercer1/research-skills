# 工具地图 — 能力 → 脚本/工具 + 精确调用

本 skill 自带 4 个脚本（WoS 检索 / 摘要富化 / 相关性打分 / 候选池），外加 vendored ASReview 兼容层。检索 + 打分 + 改写回路全在本地脚本里；下游取全文 / 入库交给既有 skill。

> 环境注记：`WebSearch`/`WebFetch` 可能被网关拦截；学术检索用本 skill 的 WoS 客户端 + 摘要富化（OpenAlex/Crossref/S2 直连）。

## 环境与运行前缀

> Python 版本注意：本机默认 `uv run --no-project python` 解析到 Python 3.14，但 numpy 2.4 在 3.14 上有 BLAS FPE 崩溃 bug（`numpy/__init__.py blas_fpe_check` 处 fatal exception）。**relevance.py 必须用 Python 3.11/3.12 运行**（`--python 3.11`）。wos_pool.py / wos_search.py / abstract_enrich.py 纯标准库或仅 requests，3.14 亦可。

```powershell
# 纯标准库脚本（池）— 任意 Python
uv run --no-project python "${CLAUDE_SKILL_DIR}/scripts/wos_pool.py" <cmd> --pool "<wd>/pool.json" ...

# 需要 requests（WoS 检索 / 摘要富化）— 任意 Python
uv run --no-project --with requests python "${CLAUDE_SKILL_DIR}/scripts/wos_search.py" <cmd> ...
uv run --no-project --with requests python "${CLAUDE_SKILL_DIR}/scripts/abstract_enrich.py" enrich --pool "<wd>/pool.json"

# 需要 numpy + sentence-transformers（相关性打分）— 必须 Python 3.11/3.12
# 首次那台机器先置备 SPECTER2 权重(~441MB)：跑一次 model_tool.py provision（下到 HF 缓存，
# 每机一份、跨 cc-switch 重部署持久，之后使用时不再下载）。本机经代理(HTTP_PROXY=127.0.0.1:7897)
# 可直连 HF，已实测成功；若代理失效，设 HF_ENDPOINT=https://hf-mirror.com 或 unset HTTP_PROXY/HTTPS_PROXY。
# 离线/内网机器：provision --to <dir> + WOS_SPECTER_PATH，或 export 到 <skill>/models/specter2_base/
# （见 references/deployment.md）；实在无模型可加 --no-sem 降级。
uv run --no-project --python 3.11 --with numpy --with sentence-transformers `
    python "${CLAUDE_SKILL_DIR}/scripts/relevance.py" <cmd> --pool "<wd>/pool.json" ...

# 模型置备/校验（每机一次；离线部署见 references/deployment.md）
# provision=每机一次性下载(幂等)，where=状态，export=拷进技能(air-gap)，verify [--load]=校验
uv run --no-project --with huggingface_hub python "${CLAUDE_SKILL_DIR}/scripts/model_tool.py" provision
uv run --no-project python "${CLAUDE_SKILL_DIR}/scripts/model_tool.py" where|export|verify [--load]

# suggest 额外需要 scikit-learn + pandas（vendored ASReview Tfidf 依赖）
uv run --no-project --python 3.11 --with numpy --with scikit-learn --with pandas `
    python "${CLAUDE_SKILL_DIR}/scripts/relevance.py" suggest --pool "<wd>/pool.json" --round N --topic "..."
```

`${CLAUDE_SKILL_DIR}` = wos-research 安装目录。**cc-switch 注记**：cc-switch 从 GitHub 仓库树重部署会覆盖/清理技能内 `models/`，故模型的持久落点用 HF 缓存（`provision`，每机一份）或技能外的 `WOS_SPECTER_PATH`，勿依赖 `<skill>/models/`。首次那台机器先 `provision` 一次即可，之后使用时不再下载。

## API key（硬约束）

- `WOS_API_KEY`：进程 env → `<skill>/.env` → Windows 注册表 HKCU/HKLM Environment（`_common.hydrate_env_from_registry`）。**绝不**出现在命令行/日志/报告。`wos_search.py health` 用 `mask_key` 只显示首尾 4 字符。
- 可选 `OPENALEX_EMAIL` / `CROSSREF_MAILTO` / `S2_API_KEY`：提升对应富化源的 polite pool / 限速。同样走 env→.env→注册表。

## 阶段 0 · 立题与定档
`wos_pool.py init --topic "..." --protocol-json '{...}'`（协议字段见 [schemas/pool.schema.json](../schemas/pool.schema.json)：question/sub_questions/concepts/inclusion/exclusion/wos_filters/mode/budget{max_queries,max_records,Q_threshold,tau}）。

## 阶段 1 · WoS 检索

| 用途 | 脚本/命令 | 关键参数 |
|---|---|---|
| 连通性自检 | `wos_search.py health` | `--query "PY=2024"` |
| 单页检索 | `wos_search.py search` | `--query "TS=(...)" --limit 50 --page 1 --out r.json` |
| 多页到 max | `wos_search.py search-all` | `--query "TS=(...)" --max 300 --out r.json` |
| 调试原始响应 | `wos_search.py raw` | `--query ... --out raw.json` |

query 语法见 [wos-query-syntax.md](wos-query-syntax.md)。WoS Starter：`limit`≤50，`page` 翻页；5 req/s，5000 req/day（Member 档）。**Starter 不返回摘要/KP/WC**——下阶段富化。

## 阶段 1b · 摘要富化（Starter 必需）

| 用途 | 脚本/命令 | 说明 |
|---|---|---|
| 按 DOI 三级回退补摘要 | `abstract_enrich.py enrich --pool <pool.json>` | OpenAlex→Crossref→S2，写回 `entry.abstract` + `abstract_source` |

无 DOI 或三级皆失败的条目标 `abstract_source:"none"`，打分时降权。OpenAlex 摘要来自 `abstract_inverted_index`（token→positions 反转）；Crossref 是 JATS XML（剥标签）；S2 用 `fields=abstract` 显式请求。

## 阶段 2 · 相关性打分

| 用途 | 脚本/命令 | 关键参数 |
|---|---|---|
| 模型预检（每机首次） | `model_tool.py where` → 未置备则 `provision` | 保证 `score` 不中途下载 ~441MB 权重 |
| 逐篇 BM25+SPECTER2 打分 | `relevance.py score` | `--topic "<主题句>" --round N [--all] [--no-sem]` |
| LLM 精排边界/分歧篇 | 主 agent 调 Claude | 读 title+abstract+关键词 → per_doc∈[0,1] + 理由 → `wos_pool.py setscore --id --score --components '{"llm":...}'` |

`score` 输出会列出 borderline/disagreement 的 `[@id]`，主 agent 据此精排。`setscore --tau` 可自动标 included/excluded。

## 阶段 3 · 质量评估 Q

| 用途 | 脚本/命令 | 关键参数 |
|---|---|---|
| 集合级 Q + 四分量 | `relevance.py quality` | `--topic "..." --round N --query "<TS=...>" --records-found <总命中>` |
| 池态概览 | `wos_pool.py stats` | — |

`quality` 把 Q 写进 `pool.iterations[round]`，算 ΔQ，打印 STOP hint（Q 达标 / 收敛）。

## 阶段 4 · 改写建议

| 用途 | 脚本/命令 | 关键参数 |
|---|---|---|
| Rocchio 扩展/排除词 | `relevance.py suggest` | `--round N --topic "..." [--k 10] [--n-expansion 8] [--n-exclusion 5]` |

产出两个排序列表写入 `pool.iterations[round].refinement`。主 agent 据此 + 子问题缺口组织下一轮 `TS=(...)`（OR 扩展、NOT 排除、必要时加 PY/WC/DT 收窄），回阶段 1。

## 阶段 5 · 判停
停止准则 4 选 1（见 [methodology.md](methodology.md) §六）：Q≥Q_threshold / |ΔQ|<ε 连续 2 轮 / 连续 N 篇 per_doc<τ / 预算触顶。前两条由 `quality` 的 STOP hint 提示；第三条由 vendored `NConsecutiveIrrelevant` 判（主 agent 用 `wos_pool.py list --round N --scored-only` 看尾部）；第四条主 agent 自查 `max_queries`/`max_records`。

## 阶段 6 · 交付

| 用途 | 脚本/命令 | 说明 |
|---|---|---|
| 相关文献清单 | `wos_pool.py readinglist --out <wd>/results.md` | 仅 per_doc≥τ 的条目，按分降序 |
| 检索质量审计 | `wos_pool.py quality-report --out <wd>/quality.md` | 每轮 query/命中/Q/改写/停止 |
| 引用核验（gate） | `wos_pool.py check --review <文件/-/内联>` | 每 `[@id]` 必须解析到 per_doc≥τ 条目，孤儿即非零退出 |

## 下游衔接（取全文 / 入库，可选）

| 用途 | 复用对象 | 调用 |
|---|---|---|
| 抓正文进上下文 | **paper-fetch** MCP | `mcp__paper-fetch__resolve_paper` → `has_fulltext` → `fetch_paper`（`query`=DOI）|
| 下 PDF 到磁盘 | **scansci-pdf** MCP | `mcp__scansci-pdf__scansci_pdf_download`（`identifier`=DOI, `output_dir=<wd>/pdfs`）|
| OCR 扫描件 | **mineru-ocr** 脚本 | `uv run --no-project --with requests python "${HOME}/.claude/skills/mineru-ocr/ocr.py" "<pdf>"` |
| 入 Zotero + Obsidian | **literature-ingest** skill | `Skill` 工具，传 PDF 路径 |

登记获取状态：`wos_pool.py setpath --id <id> --status acquired|abstract-only|failed --pdf ... --ocr ...`。

## lit-review 衔接（作为检索源）

wos-research 可被 lit-review 当一个 WoS 检索源复用：用 `wos_search.py search-all` 产 records.json，按 lit-review 的 `--json` 格式 `litpool.py add --via wos` 入其候选池。本 skill 的 `relevance_score` 字段对 lit-review 透明（lit-review 用自己的 relevance 标签），不冲突。

## <a id="scripts"></a>脚本子命令速览

### wos_pool.py
| 子命令 | 作用 |
|---|---|
| `init` | 建池 + 写协议 |
| `add` | 入池（去重 by UT→DOI→arXiv→标题 + provenance）|
| `tag` | 设 relevance/quality/exclusion reason |
| `setscore` | 写 per_doc 分 + components（可 `--tau` 自动标）|
| `setabstract` | 写摘要 + source（富化后）|
| `setpath` | 获取状态 + pdf/ocr 路径 |
| `readinglist` | 导出 per_doc≥τ 清单 |
| `quality-report` | 导出迭代审计 |
| `check` | 核验 `[@id]` 解析到 per_doc≥τ 条目 |
| `stats` | 计数 + 迭代摘要 + score 分布 |
| `list` | 列条目（按分降序，可过滤）|

### wos_search.py
`health` / `search` / `search-all` / `raw`（见上）。

### abstract_enrich.py
`enrich`（见上）。

### relevance.py
`score` / `quality` / `suggest`（见上）。

### model_tool.py
`provision`（每机一次性置备，幂等）/ `where`（状态）/ `export`（拷进 `<skill>/models/`，air-gap）/ `verify [--load]`（校验）。仅 `provision` 需 huggingface_hub、`--load` 需 sentence-transformers，其余纯标准库。

### asreview_compat/（vendored，Apache-2.0）
`Tfidf`/`OneHot`（候选词源）、`Max`/`HybridMaxUncertainty`/...（重排）、`NConsecutiveIrrelevant`/...（停止）、`Balanced`（类不平衡）、`loss`/`ndcg`/`wss_at_recall`（评估）。主 agent 一般不直接调，由 relevance.py 内部用。
