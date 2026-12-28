---
name: wos-research
description: 端到端 Web of Science 迭代式文献调研——基于相关性反馈自动改写 query 直到检索质量达标。用 WoS Starter API 在 Core Collection 检索，BM25+SPECTER2 委员会 + LLM 精排算逐篇相关性与集合级"检索质量系数 Q"，Rocchio 伪相关反馈迭代扩同义/排噪声，三档 quick/standard/deep 对应松严标准（idea 查重松、课题方向设计严）。Use when the user wants Web of Science / WoS / Clarivate 文献检索, 迭代式 query 优化, 检索质量评估, 判断 idea 是否被实现过, 为课题方向做文献调研, relevance-aware literature search, or 基于相关性反馈的 query 自动改写。已知 DOI/标题单篇 → 先自行取得全文（本仓库不提供下载）再用 evidence-extraction / literature-ingest；开放式主题综述 → 用 lit-review；本 skill 专注于 WoS 检索 + 相关性驱动的 query 迭代。
license: MITNC-1.0
---

# wos-research

> **路径约定（跨 agent）**：`${SKILL_DIR}` = 本 `SKILL.md` 所在目录；`${SKILLS_ROOT}` = 所有 skill 的公共安装根（即 `${SKILL_DIR}/..`）。已配置依赖根时优先用 `rs run <skill> <script>`；文中的 `uv run --no-project` 是零配置兜底。直接调用脚本时请把这两个占位符替换为实际绝对路径（或先 export），不要硬编码 `~/.claude`。

把一个研究主题，做成**相关性达标的 WoS 文献集 + 检索质量审计**。核心不是"搜一次就完"，而是**带相关性反馈的迭代检索**：宽 query 一次返回上千篇但真相关只 ~10% 时，要能在无人工标注下给一个"检索质量系数 Q"评判检索质量；Q 不达标就据上轮结果改写 query（扩同义、排噪声）再搜；达标即返回相关文献。

五个贯穿始终的 leading word：**query**（WoS `TS=` 检索式）、**Q**（检索质量系数，[0,1]，无标签）、**改写**（Rocchio 伪相关反馈产扩展/排除词）、**收敛**（ΔQ 平坦即停）、**交付**（per_doc≥τ 的真实 WoS 记录）。

## 候选池与接地（贯穿全程的硬约束）

所有检索到的文献都进**候选池** `pool.json`，由 `scripts/wos_pool.py` 确定性维护（去重 by UT→DOI→arXiv→标题、provenance 台账、`relevance_score`、迭代审计、`[@id]` 引用核验）。标准调用：

```powershell
uv run --no-project python "${SKILL_DIR}/scripts/wos_pool.py" <子命令> --pool "<工作目录>/pool.json" <参数>
```

**接地铁律**：交付清单里每条引用写成 `[@id]`，且该 `id` 必须是池中 `relevance_score ≥ τ` 的真实 WoS 记录。阶段 6 由 `wos_pool.py check` 强制，孤儿引用即失败。池只装真实检索到的记录（带真实 UT/DOI），模型无法凭空造。

<!-- preflight-contract:v1 -->
## Mandatory preflight contract（开工前必跑，唯一检测入口）

执行任何检索 / 打分 **业务命令前**，必须先运行本 skill 的 preflight——它是**唯一合法**的环境/依赖/模型/secret 检测入口（确定性、只读、无副作用）。用**你选定的 wos 解释器**跑（语义层 relevance.py 需 Python 3.11/3.12 + numpy + sentence-transformers，故 preflight 只在该解释器下才如实报语义层；`uv run --no-project python …` 是等价启动器，但会在 uv 临时解释器下把语义层报成未就绪）：

```powershell
python "${SKILL_DIR}/scripts/preflight.py" --json-only   # 或 py -3.12 …，或某 conda env 的 python.exe
```

**不得自行**：读/打印/搜索 `WOS_API_KEY`（或任何 key）；打开 `.env` 判断 key 在否；查注册表 secret；`echo $env:WOS_API_KEY` / `Get-ChildItem Env:`；用 `os.getenv()` / `Test-Path .env` / `python -c "import numpy"` 代替 preflight；枚举 / 挑选 / 验证 Python 解释器 / conda 环境；因用户口头"已配置"而跳过 preflight；preflight 返回 `unavailable` 后继续自探 secret / 依赖 / 解释器。

**只依据 preflight JSON 决策**（字段/CLI 见 [schemas/preflight.schema.json](schemas/preflight.schema.json) 与 [权威契约](../shared/references/preflight-contract.md)）：
- `status=available`（`capabilities.full_quality_loop=true`）→ 用 `runtime.resolved_command_prefix` 跑全流程（BM25+SPECTER2 委员会 + Q）。
- `status=degraded`（`wos_search=true` 但 `specter2_scoring=false`）→ WoS 检索可跑；语义通道不就绪则 `relevance.py --no-sem` 降级为 BM25-only，并在报告注明降级；缺项按 `who` 处置（`who:agent` 装包/置备模型**先征得同意**、`who:user` 换 3.11/3.12 解释器按 [setup.md](references/setup.md) 配）。
- `status=unavailable`（无 key → `wos_search=false`）→ **不再探测 key**；`blocking` 指出缺口，按 setup.md 配好再来。
- `status=error`（或 `--strict` 退出 2）→ 标配置故障、别当"key 缺失"、不自探。

Secret 只报 `{present, source}`，绝不出明文/掩码/`.env` 内容。

## API key（硬约束）

`WOS_API_KEY` 的**存在性由 preflight 判定**（解析顺序 进程 env → `<deps_root>/secrets/.env` → `<skill>/.env` → Windows 注册表 HKCU/HKLM）——调用方不自探。它**绝不**出现在命令行/日志/报告。preflight 报 `unavailable`（无 key）即停，按 [references/setup.md](references/setup.md#wos-api-key) 配好再来。

## 首次部署（每机一次）

相关性打分的语义通道需 SPECTER2 权重 `allenai/specter2_base`（~441MB）。是否就绪由 **preflight 的 `capabilities.specter2_scoring`** 报告——不必手工探测。未就绪且需要语义通道时，置备是 `who:agent` 动作（**先征得用户同意**）：**首选** `rs deps model`（下到 `<deps_root>/models/specter2_base`，幂等、每机一次）；手工兜底 `model_tool.py provision`。离线/内网机器、放进受控目录、`WOS_SPECTER_PATH`、或 `relevance.py --no-sem` 降级为 BM25 的细则，见 [references/setup.md](references/setup.md#specter2) 与 [references/deployment.md](references/deployment.md)。

## 模式

开工前定档（细则见 [references/modes.md](references/modes.md)）：

- **quick 速览** — 松标准（Q_threshold=0.45, τ=0.50），1–2 轮。适用"判断 idea 是否被实现过"。
- **standard 标准（默认）** — Q_threshold=0.65, τ=0.60，≤4 轮。通用调研。
- **deep 深研** — 严标准（Q_threshold=0.78, τ=0.65），≤8 轮至收敛。适用"为课题设计下一步方向"。

## 工作目录

在当前工作区建 `wos-research-<主题短横线slug>/`，内含 `pool.json`、`records_r*.json`、`results.md`、`quality.md` 及最终 `search-report.md`。

## 工作流（严格按阶段顺序；每阶段满足**完成判据**才前进，gate 失败即停并报告）

> 运行前缀与 Python 版本注意：`wos_pool.py` 纯标准库（任意 Python）；`wos_search.py`/`abstract_enrich.py` 仅 requests；`relevance.py` 需 numpy + sentence-transformers，**必须 Python 3.11/3.12**（3.14 上 numpy 2.4 BLAS 崩溃）。精确命令见 [references/tool-map.md](references/tool-map.md)。
> **模型预检**：首次打分前跑一次 `model_tool.py where`，未置备则 `provision`（见上「首次部署（每机一次）」），避免阶段 2 中途下载 ~441MB。

### 阶段 0 · 立题与定档
- 与用户把模糊主题澄清成：**聚焦问题 + 3–5 子问题 + 纳入/排除 + WoS 字段过滤（PY/WC/DT）+ 档位 + 预算(max_queries/max_records/Q_threshold/tau)**。可用 `mcp__deepseek_search__research` 摸清主题术语。
- `wos_pool.py init --topic --protocol-json '{...}'` 写池（字段见 [schemas/pool.schema.json](schemas/pool.schema.json)）。
- **Gate**：协议回显用户确认范围后再检索。
- **完成判据**：协议含 聚焦问题 + ≥2 子问题 + 纳入标准 + 档位 + 预算。

### 阶段 1 · 首检索
- 据子问题构造初始 `TS=(...)` query（参考 [references/wos-query-syntax.md](references/wos-query-syntax.md)）。
- `wos_search.py search-all --query "<TS=...>" --max <max_records> --out records_r1.json`（Starter 50/页翻页，5 req/s，5000 req/day）。
- `wos_pool.py add --json records_r1.json --via wos --detail "round1:<query>" --round 1`。
- **完成判据**：本轮记录已入池，`add` 报告 new/merged 计数已记录。

### 阶段 1b · 摘要富化（Starter 必需）
- `abstract_enrich.py enrich --pool`：按 DOI 三级回退（OpenAlex→Crossref→S2）补摘要，写回 `entry.abstract` + `abstract_source`。无 DOI 或皆失败的标 `abstract_source:"none"`。
- **完成判据**：池中 entry 要么有摘要要么标 none（不静默缺字段）。

### 阶段 2 · 打分
- **模型预检（每机首次）**：跑 `model_tool.py where`；若 NOT provisioned → `model_tool.py provision`（幂等，已置备秒回），保证 `score` 不在工作流中途下载权重。
- `relevance.py score --pool --topic "<主题句>" --round N`：BM25(k1=1.5,b=0.75)+SPECTER2 委员会算每篇 per_doc ∈[0,1] 并 `setscore` 回写；输出 borderline/disagreement 的 `[@id]`。
- 主 agent 对分歧/边界篇做 **LLM 精排**：读 title+abstract+关键词 → per_doc∈[0,1] + 一词理由 → `wos_pool.py setscore --id --score --components '{"llm":...}' --tau <τ>` 覆写（`--tau` 自动标 included/excluded）。
- **完成判据**：本轮每个 entry 有 `relevance_score`；边界篇已精排。

### 阶段 3 · 质量评估
- `relevance.py quality --pool --round N --topic "..." --query "<TS=...>" --records-found <总命中>`：算 Q + 四分量（topk_score/share_relevant/centroid_cos/kw_jaccard），写进 `pool.iterations[N]`，算 ΔQ，打印 STOP hint。
- `wos_pool.py stats` 看分布。
- **完成判据**：Q 已算并落盘，iteration 记录含 query/Q/分量。

### 阶段 4 · 判停/改写
- **停止准则 4 选 1**（见 [references/methodology.md](references/methodology.md) §六）：① Q ≥ Q_threshold；② 连续 2 轮 |ΔQ| < ε（ε=0.03）；③ 本轮新入库连续 N 篇 per_doc < τ（N 按 mode）；④ 预算触顶（max_queries/max_records）。前两条看 `quality` 的 STOP hint；第三条 `wos_pool.py list --round N --scored-only` 看尾部；第四条主 agent 自查。
- 命中任一 → 进阶段 6；否则 `relevance.py suggest --pool --round N --topic "..."` 产出扩展词/排除词（Rocchio，β=0.75/γ=0.2）。
- 主 agent 据建议 + 子问题缺口改写下一轮 `TS=(...)`（OR 扩同义、`NOT` 排噪声、必要时加 PY/WC/DT 收窄），回阶段 1（round+1）。**不要推倒重来**——在原 query 基础上迭代。

### 阶段 5 · 迭代
- 重复 1→4 直到停止准则命中。每轮入池均去重；provenance 记 `roundN:<query>`。

### 阶段 6 · 交付
- `wos_pool.py readinglist --out <wd>/results.md`：仅 per_doc≥τ 的条目，按分降序。
- `wos_pool.py quality-report --out <wd>/quality.md`：迭代审计（每轮 query/命中/Q/改写/停止原因）。
- 按 [templates/search-report.md](templates/search-report.md) 写 `search-report.md`，引用一律 `[@id]`。
- **接地核验（gate）**：`wos_pool.py check --review <wd>/search-report.md` 必须通过（零孤儿引用）。
- 若因预算停止但 Q 未达标，**显式"覆盖局限"段**报告缺口，不假装完整。
- 可选：把高相关文献 handoff 给**你自己的下载方案**取全文、`literature-ingest` 入库（衔接见 [references/tool-map.md](references/tool-map.md)；本仓库不提供下载器）。

## 完成判定
- 走到阶段 6 且 `check` 通过、`results.md` + `quality.md` + `search-report.md` 齐备，即视为本次调研结束。
- 任一 gate 失败：停在该阶段，给结构化报告——卡在哪、为什么、下一步。

## 相关性算法速览（详见 [references/methodology.md](references/methodology.md)）
- **per_doc** = w_bm25·BM25_norm + w_sem·SPECTER2_cos（默认 0.5/0.5）；缺摘要篇降权 ×0.7。
- **Q** = 0.35·topk + 0.30·share + 0.25·centroid + 0.10·jaccard（无标签）。
- **改写** = Rocchio 伪相关反馈（top-k 伪相关 Dr / bottom-k 伪不相关 Dnr）。
- ASReview v2 类（Apache-2.0）vendored 在 `scripts/asreview_compat/`：Tfidf 候选词、Max 重排、NConsecutiveIrrelevant 停止、wss_at_recall 评估。SPECTER2 与 BM25 与 Q 合成为本 skill 自有代码。
