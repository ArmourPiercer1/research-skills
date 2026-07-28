---
name: wos-research
description: 端到端 Web of Science 迭代式文献调研——基于相关性反馈自动改写 query 直到检索质量达标。用 WoS Starter API 在 Core Collection 检索，BM25+SPECTER2 委员会 + LLM 精排算逐篇相关性与集合级"检索质量系数 Q"，Rocchio 伪相关反馈迭代扩同义/排噪声，三档 quick/standard/deep 对应松严标准（idea 查重松、课题方向设计严）。Use when the user wants Web of Science / WoS / Clarivate 文献检索, 迭代式 query 优化, 检索质量评估, 判断 idea 是否被实现过, 为课题方向做文献调研, relevance-aware literature search, or 基于相关性反馈的 query 自动改写。已知 DOI/标题单篇 → 用 paper-fetch-skill；开放式主题综述 → 用 lit-review；本 skill 专注于 WoS 检索 + 相关性驱动的 query 迭代。
---

# wos-research

把一个研究主题，做成**相关性达标的 WoS 文献集 + 检索质量审计**。核心不是"搜一次就完"，而是**带相关性反馈的迭代检索**：宽 query 一次返回上千篇但真相关只 ~10% 时，要能在无人工标注下给一个"检索质量系数 Q"评判检索质量；Q 不达标就据上轮结果改写 query（扩同义、排噪声）再搜；达标即返回相关文献。

五个贯穿始终的 leading word：**query**（WoS `TS=` 检索式）、**Q**（检索质量系数，[0,1]，无标签）、**改写**（Rocchio 伪相关反馈产扩展/排除词）、**收敛**（ΔQ 平坦即停）、**交付**（per_doc≥τ 的真实 WoS 记录）。

## 候选池与接地（贯穿全程的硬约束）

所有检索到的文献都进**候选池** `pool.json`，由 `scripts/wos_pool.py` 确定性维护（去重 by UT→DOI→arXiv→标题、provenance 台账、`relevance_score`、迭代审计、`[@id]` 引用核验）。标准调用：

```powershell
uv run --no-project python "${CLAUDE_SKILL_DIR}/scripts/wos_pool.py" <子命令> --pool "<工作目录>/pool.json" <参数>
```

**接地铁律**：交付清单里每条引用写成 `[@id]`，且该 `id` 必须是池中 `relevance_score ≥ τ` 的真实 WoS 记录。阶段 6 由 `wos_pool.py check` 强制，孤儿引用即失败。池只装真实检索到的记录（带真实 UT/DOI），模型无法凭空造。

## 环境自检与配置（开工前先跑）

用**你选定的 Python 解释器**跑一次确定性、只读的自检（不依赖 uv；`uv run` 只是等价快捷方式）：

```powershell
python "${CLAUDE_SKILL_DIR}/scripts/check_env.py"   # 或 py -3.12 …，或某个 conda env 的 python.exe
```

它只读地查：解释器版本、`WOS_API_KEY` 是否可解析（只报在否+掩码，**绝不打印明文**）、当前解释器能否 import requests/numpy/sentence-transformers、SPECTER2 是否已置备；打印清单 + 最后一行 JSON（`blocking / needs_user / agent_can_offer`）。据 JSON 处置：`who:agent` 项（装包、`model_tool.py provision`）**先征得用户同意再代做**；`who:user` 项（拿 key、换 3.11/3.12 解释器）按 [references/setup.md](references/setup.md) 逐步引导用户。有 `blocking` 未清即停在此、先配好。下面「API key」与「首次部署」两节是其中两项的细则。

## API key（硬约束）

`WOS_API_KEY` 解析顺序：进程 env → `<skill>/.env` → Windows 注册表 HKCU/HKLM Environment（解决 VS Code 早于 env 设置启动的会话看不到变量）。**绝不**出现在命令行/日志/报告。首次无 key 即停并提示去 Clarivate Developer Portal 申请。

## 首次部署（每机一次）

相关性打分（阶段 2/3）的语义通道需 SPECTER2 权重 `allenai/specter2_base`（~441MB）。**每台机器只需置备一次**：首次进入阶段 2 前，工作流自动跑一次 `model_tool.py provision` 把权重下到 HuggingFace 缓存（`~/.cache/huggingface`，每机一份、跨 cc-switch 重部署持久），之后所有运行直接复用、**使用时不再下载**；已置备则 `provision` 秒回空操作。

```powershell
# 状态查询（将加载哪条路径 / 是否已置备）
uv run --no-project python "${CLAUDE_SKILL_DIR}/scripts/model_tool.py" where
# 一次性置备（幂等；仅需 huggingface_hub，不必加载 torch；遵守 HF_ENDPOINT 镜像与代理）
uv run --no-project --with huggingface_hub python "${CLAUDE_SKILL_DIR}/scripts/model_tool.py" provision
```

离线/内网机器，或想把模型放进可见的受控目录/共享盘，见 [references/deployment.md](references/deployment.md)（`provision --to <dir>` + `WOS_SPECTER_PATH`，或 `export` 到 `<skill>/models/`）。实在不便放模型，`relevance.py score/quality` 可加 `--no-sem` 降级为 BM25-only（质量下降）。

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
- 可选：把高相关文献 handoff 给 `paper-fetch`/`scansci-pdf` 取全文、`literature-ingest` 入库（衔接见 [references/tool-map.md](references/tool-map.md)）。

## 完成判定
- 走到阶段 6 且 `check` 通过、`results.md` + `quality.md` + `search-report.md` 齐备，即视为本次调研结束。
- 任一 gate 失败：停在该阶段，给结构化报告——卡在哪、为什么、下一步。

## 相关性算法速览（详见 [references/methodology.md](references/methodology.md)）
- **per_doc** = w_bm25·BM25_norm + w_sem·SPECTER2_cos（默认 0.5/0.5）；缺摘要篇降权 ×0.7。
- **Q** = 0.35·topk + 0.30·share + 0.25·centroid + 0.10·jaccard（无标签）。
- **改写** = Rocchio 伪相关反馈（top-k 伪相关 Dr / bottom-k 伪不相关 Dnr）。
- ASReview v2 类（Apache-2.0）vendored 在 `scripts/asreview_compat/`：Tfidf 候选词、Max 重排、NConsecutiveIrrelevant 停止、wss_at_recall 评估。SPECTER2 与 BM25 与 Q 合成为本 skill 自有代码。
