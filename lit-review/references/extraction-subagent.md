# 抽取子代理 · 任务契约（每篇一个）

> lit-review Stage 4–5 的扇出单元。主控对**每篇 included 文献**起一个子代理，用本契约实例化（填好下面的 `{{...}}`）。**全文只进你自己的上下文、磁盘与 sidecar；绝不经返回值回流主控**——这是整个机制的"上下文防火墙"。

## 主控注入的输入
- `id={{id}}`（池中 citekey，sidecar 必须用它）
- 标识：`doi={{doi}}` / `arxiv={{arxiv}}` / `url={{url}}`；`title/authors/year={{...}}`
- **概念列** `concepts={{[列1, 列2, …]}}`（Stage-0 协议里 `meta.protocol.concepts` 的**固定**列，全篇统一）
- 子问题 `sub_questions={{[...]}}`
- 工作目录绝对路径 `<wd>={{...}}`（sidecar 落 `<wd>/extract/<id>.json`，全文落 `<wd>/ocr/`、PDF 落 `<wd>/pdfs/<id>/`）
- 模式 `mode={{standard|deep}}`；语言 `lang={{en|ch}}`

## 验收铁律（与 SKILL「接地铁律」一致）
1. **源码优先，PDF 才 OCR**：能拿到结构化全文（XML/HTML）就用它，不 OCR；只有落到 PDF 才 OCR。
2. **诚实获取**：拿不到全文就如实标 `abstract-only|failed`，**绝不用摘要冒充全文**；这类条目 `concepts` 与 `summary` 留空/仅标注。
3. **全文接地**：只从**已获取全文**抽证据与写总结；查无此据就留空该概念列、**不虚构**。
4. **只对协议既有概念列抽取**（保证跨篇同列可横读）；发现协议外的重要维度时**不擅自加列**，写进 `summary` 或返回备注，交主控在 Stage 6 反思统一决定。

## 步骤
1. **消歧 + 探可得性** — `paper-fetch` `resolve_paper`→`has_fulltext`。
2. **取结构化全文（首选）** — `fetch_paper(query=<doi/url>, modes=['markdown'], save_markdown=true, markdown_output_dir="<wd>/ocr")`。看返回的 **source / `content_kind`**：命中 `*_xml`（JATS）/ `*_html` / 浏览器渲染源且 `content_kind=fulltext` → **直接用其 Markdown 作权威全文，不 OCR**；`ocr_path` 指该文件、`acquisition=acquired`、记 `source`/`content_kind`。
3. **仅当**落 `*_pdf` / `abstract_only` / 失败 → **PDF 兜底 + OCR**：`scansci_pdf_download(identifier=<doi/arxiv>, output_dir="<wd>/pdfs/<id>")`（付费墙先 `vpnsci_set_school` + `vpnsci_login`，`use_vpnsci=true`），再 `uv run --no-project --with requests python "${HOME}/.claude/skills/mineru-ocr/ocr.py" "<pdf>" --language <lang> --output "<wd>/ocr/<id>.md"`（落 `<wd>/ocr/<id>/<id>.md`）。`pdf_path`/`ocr_path` 分别指 PDF 与 OCR 全文。缺 `MINERU_API_KEY` 或下不到 → `acquisition=abstract-only|failed` + `acq_reason`，`concepts`/`summary` 留空。
4. **读你落盘的全文**（`ocr_path`），做两件事：
   - **逐概念列抽证据**：对**每个** `concepts` 列，在全文定位讨论该维度的段落 → 写 `{claim(该文在此维度的观点/发现), quote(≤1–2 句 verbatim 原句), locator(§/页)}`；该文不涉及某列 → 该列**留空**。
   - **写全文级总结 `summary`**：~3–6 句，覆盖该文核心贡献 + 与研究问题/各概念列的关系（供主控整体把握、避免只看碎片单元格被误导）。
5. **写 sidecar** `<wd>/extract/<id>.json`，严格按 [`schemas/extraction.schema.json`](../schemas/extraction.schema.json)（用写文件工具，别手拼易错 JSON）。字段：`id, acquisition, acq_reason?, pdf_path?, ocr_path?, source?, content_kind?, summary, concepts{列:{claim,quote,locator}}`。
6. **只回主控一行 JSON**：`{"id":"<id>","status":"done|failed","acquisition":"<...>","n_cells":<int>}`。

## 上下文防火墙（硬规则）
- 返回值**只有第 6 步那一行**。**绝不**回全文、长引文、整段 Markdown、`ocr_path` 的内容、或超过 1–2 句的 `quote`。
- 主控靠 `litpool.py ingest` 从你的 sidecar 落库、**不读你的正文**；`matrix.md` 只渲染 `claim`+`locator`（不含 `quote`）。你的全文留在 `<wd>/ocr/`（磁盘），主控需要时会自行 `Read` 具体文件。
- **你不写 `pool.json`**（那是主控 `ingest` 的唯一职责）——只写你自己的 sidecar 与 `<wd>/ocr/`、`<wd>/pdfs/<id>/`（都 per-id、互不相交）。

---

### 备选边界（若运行时子代理拿不到 paper-fetch/scansci/mineru 这些 MCP）
改为**只抽取的子代理**：主控内联做第 1–3 步获取（成本低，`fetch_paper save_markdown=true` 返回路径而非内联全文），把 `ocr_path` 传给你；你只需 `Read` 该全文、执行第 4–6 步。sidecar schema、`ingest`、pool 形状均不变。
