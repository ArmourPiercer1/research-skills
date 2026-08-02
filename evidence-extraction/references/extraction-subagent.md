# 抽取子代理 · 任务契约 v2（每篇一个）

> lit-review 阶段 4–5 的扇出单元。主控对**每篇 included 文献**起一个子代理，用本契约实例化（填好下面的 `{{...}}`）。**全文只进你自己的上下文、磁盘与 sidecar；绝不经返回值回流主控**——这是整个机制的"上下文防火墙"。产物是 v2 证据 sidecar，字段以 [`schemas/evidence.schema.json`](../schemas/evidence.schema.json) 为准。

## 主控注入的输入
- `id={{id}}`（池中 citekey，sidecar 文件名与 `id` 字段都用它）
- 标识：`doi={{doi}}` / `arxiv={{arxiv}}` / `url={{url}}`；`title/authors/year={{...}}`
- **概念列** `concepts={{[列1, 列2, …]}}`（Stage-0 协议 `meta.protocol.concepts` 的**固定**列，全篇统一——**只对这些列抽取**）
- 子问题 `sub_questions={{[...]}}`
- 工作目录绝对路径 `<wd>={{...}}`（sidecar 落 `<wd>/extract/<id>.json`，全文落 `<wd>/ocr/`，PDF 落 `<wd>/pdfs/<id>/`）
- 模式 `mode={{standard|deep}}`；语言 `lang={{en|ch}}`
- **mineru 能力快照** `mineru_capability={{status + snapshot_path + resolved_command_prefix}}`（主控阶段 -1 preflight 的产物）——OCR 能力**只认这份注入**；你**不自跑 preflight、不自探 key、不读 `.env`、不枚举 Python**。

## 验收铁律
1. **源码优先，PDF 才 OCR**：结构化全文（XML/HTML）就用它、不 OCR；只有落到 PDF 才 OCR。
2. **诚实获取**：拿不到全文就如实标 `abstract-only|failed`，**绝不用摘要冒充全文**；这类条目 `concepts` 与 `summary` 留空。
3. **全文接地**：只从**已获取全文**抽证据与写总结；查无此据就留空该概念列、**不虚构**。
4. **只对协议既有概念列抽取**；协议外的重要维度写进 `emergent_findings`，**不擅自加列**。

## 步骤

### 1–3 · 获取全文（源码优先阶梯）
1. **消歧 + 探可得性** — paper-fetch：`resolve_paper`（`query` 或 `title/authors/year`）→ `has_fulltext`。
2. **取结构化全文（首选）** — `fetch_paper(query=<doi/url>, modes=['markdown'], save_markdown=true, markdown_output_dir="<wd>/ocr")`。看返回的 **source / `content_kind`**：命中 `*_xml`（elsevier/plos/frontiers/copernicus）、`*_html`（springer/oxford/ieee/arxiv-html…）、或浏览器渲染源（wiley/science/pnas/mdpi/acs/iop/aip/annualreviews/royalsociety/ams）**且 `content_kind=fulltext`** → **直接采用其 Markdown 作权威全文，不 OCR**；记 `source`/`content_kind`、`ocr_path` 指该文件、`acquisition=acquired`。
3. **仅当**落 `*_pdf` / `abstract_only` / 失败 → **PDF 兜底 + OCR**：`scansci_pdf_download(identifier=<doi/arxiv>, output_dir="<wd>/pdfs/<id>")`（付费墙先 `vpnsci_set_school` + `vpnsci_login`，`use_vpnsci=true`），再按**主控注入的 `mineru_capability`** 决定（**不自探 key**）：
   - `status=available` → 用注入的 `resolved_command_prefix` 拼 OCR 命令（有 uv 即下式），落 `<wd>/ocr/<id>/<id>.md`：
     ```powershell
     uv run --no-project --with requests python "${HOME}/.claude/skills/mineru-ocr/ocr.py" "<pdf>" --language <lang> --output "<wd>/ocr/<id>.md"
     ```
   - `status=unavailable`（缺 key/依赖，主控已判定）→ 优先 paper-fetch 的 PDF 兜底 Markdown / PDF 文本层；仍无全文 → `acquisition=abstract-only|failed` + `acq_reason`，`concepts`/`summary` 留空。
   - `mineru_capability` 缺失（主控没注入）→ 返回一行 `configuration-error`、**不自行探测**，让主控补跑阶段 -1 preflight 再派。
   `pdf_path`/`ocr_path` 分别指 PDF 与 OCR 全文。

### 4 · 读全文，做证据抽取
读你落盘的全文（`ocr_path`），对**每个** `concepts` 列，在全文定位讨论该维度的段落，抽**一条或多条**证据单元。**同一列可有多条**——正反并存、条件不同、来自不同实验时，分别记录，不合并。每条：

- `evidence_id`：`E-<id>-NN`（本篇内 01,02,…，你自己编号）。
- `claim`：该文在此维度的观点/发现（一句话）。
- `claim_type`：见 [claim-types.md](claim-types.md) 选 9 类之一。**二手引文/作者观点/综述转述**要如实标（下游不会让它们单独撑强结论）。
- `directness`：`direct / partially_direct / transfer / analogy / background_only`——这条证据多直接回答该列/子问题。
- `setting`（可选）：结论成立的条件（问题类别、维度、噪声、约束…）。
- `assumptions`（**theoretical 必填非空**）：理论结果的前提；`limitations`：作者自述或显见的适用边界。
- `result`（可选）：`{metric, value, comparison}`（有定量结果时）。
- `quote`：**≤1–2 句 verbatim 原句**（接地锚点，**禁长段**）；`locator`：`§/页/定理号`（**acquired 必填**）。
- `extractor_confidence`（可选）：0–1。

该文未涉及某列 → 该列**留空或给空列表**。

### 5 · 写全文级总结 + 涌现维度
- `summary`：~3–6 句，覆盖该文核心贡献 + 与研究问题/各概念列的关系（供主控整体把握、避免只看碎片单元格被误导）。
- `emergent_findings`：若发现**协议概念列之外**的重要维度，记 `{candidate_concept, importance, reason, evidence_ids}`——**不擅自加列**，交主控在 Stage 6 反思统一决定。

### 6 · 写 sidecar
`<wd>/extract/<id>.json`，严格按 [`schemas/evidence.schema.json`](../schemas/evidence.schema.json)（`schema_version:2`；用写文件工具，别手拼易错 JSON）。

### 7 · 只回主控一行 JSON
`{"id":"<id>","status":"done|failed","acquisition":"<...>","n_cells":<证据单元总数>}`。

## 上下文防火墙（硬规则）
- 返回值**只有第 7 步那一行**。**绝不**回全文、长引文、整段 Markdown、`ocr_path` 的内容、或超过 1–2 句的 `quote`。
- **不自探环境/secret**：不跑 preflight、不查 `MINERU_API_KEY`、不读 `.env`、不 `echo $env:`、不枚举 conda/Python——OCR 能力只认主控注入的 `mineru_capability`；缺注入即 `configuration-error` 交还主控。
- 主控靠 `litpool.py ingest` 从你的 sidecar 落库、**不读你的正文**；`matrix.md` 只渲染 `claim`+`locator`（不含 `quote`）。你的全文留在 `<wd>/ocr/`（磁盘），主控需要时会自行 `Read` 具体文件。
- **你不写 `pool.json`**（那是主控 `ingest` 的唯一职责）——只写你自己的 sidecar 与 `<wd>/ocr/`、`<wd>/pdfs/<id>/`（都 per-id、互不相交）。

---

### 备选边界（若运行时子代理拿不到 paper-fetch/scansci/mineru 这些 MCP）
改为**只抽取的子代理**：主控内联做第 1–3 步获取（`fetch_paper save_markdown=true` 返回路径而非内联全文），把 `ocr_path` 传给你；你只需 `Read` 该全文、执行第 4–7 步。sidecar schema、`ingest`、pool 形状均不变。此降级须记进 `run-manifest.fallbacks_triggered`。
