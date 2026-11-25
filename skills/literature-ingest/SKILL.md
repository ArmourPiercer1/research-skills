---
name: literature-ingest
description: >
  Ingest a local academic PDF (+ optional OCR folder) into Zotero and create/update a linked
  Obsidian literature note. Dedups against Zotero (never a duplicate parent/attachment), writes
  Zotero only through a deterministic script, builds a citekey-named note skeleton with bidirectional
  zotero:// links, and moves/links OCR full text — idempotently, never overwriting human notes.
  把本地论文 PDF(+可选 OCR) 入库 Zotero 并建/更 Obsidian 文献笔记。
  Use when the user explicitly runs /literature-ingest on a local paper, or lit-review's archive
  stage hands off an acquired PDF. Routing: 单篇已知论文取全文 → paper-fetch-skill；开放主题综述 →
  lit-review；纯下载 → scansci-pdf. Requires Zotero desktop (Better BibTeX) + Obsidian running.
argument-hint: '"<PDF path>" [--ocr "<OCR folder>"] [--dry-run]'
---

# literature-ingest

> **路径约定（跨 agent）**：`${SKILL_DIR}` = 本 `SKILL.md` 所在目录；`${SKILLS_ROOT}` = 所有 skill 的公共安装根（即 `${SKILL_DIR}/..`）。已配置依赖根时优先用 `rs run <skill> <script>`；文中的 `uv run --no-project` 是零配置兜底。直接调用脚本时请把这两个占位符替换为实际绝对路径（或先 export），不要硬编码 `~/.claude`。

**把一份本地 PDF(+可选 OCR) 安全、幂等地入库 Zotero，并在 Obsidian 建一篇以 citekey 命名的文献笔记骨架，双向链接 Zotero/OCR。** 编排 = 本 skill；Zotero 写入 = `scripts/import_pdf.py`；笔记与 OCR = Obsidian MCP。

Arguments come in via `$ARGUMENTS`: a PDF path (required), optional `--ocr "<folder>"`, optional `--dry-run`.

## 核心边界（hard constraints）
- **Zotero 写只经** `scripts/import_pdf.py`（Web API）。绝不动 `zotero.sqlite`/storage、不手拼写 API。
- **不覆盖**人工笔记正文；空值不覆盖非空；**不删/移源 PDF**；**不回显/不写入** API key（只从环境读）。
- **A1 只铺骨架**：建带空分析小节的规范笔记，不自动读全文/写总结——分析留给人。
- 破坏性操作默认禁止；同一输入重复执行结果幂等。
- 元数据不确定就**停下问用户**，绝不编造 DOI/作者/期刊/年份。

细节见 [references/workflow.md](references/workflow.md)（状态机 + 脚本契约 + 安全不变量）与 [references/vault-schema.md](references/vault-schema.md)（笔记 schema + 组织范式 + 如何用 Obsidian MCP 落笔）。

## 环境自检与配置（开工前先跑）

用**你选定的 Python 解释器**跑一次确定性、只读的自检（不依赖 uv；对本地端口只做 TCP 连通探测，不发凭证）：

```powershell
python "${SKILL_DIR}/scripts/check_env.py"   # 或 py -3.12 …，或某个 conda env 的 python.exe
```

它只读地查：解释器、`ZOTERO_API_KEY/ZOTERO_LIBRARY_ID/ZOTERO_LIBRARY_TYPE/OBSIDIAN_VAULT` 在否（密钥掩码，**不打印明文**）、当前解释器能否 import pyzotero/pymupdf/dotenv、Zotero(`127.0.0.1:23119`) 与 Obsidian REST(`27124/27123`) 是否在监听、vault 及 `10-Literature`/`20-OCR` 是否就位；输出清单 + 最后一行 JSON。据 JSON：`who:agent`（装包、建缺失子目录）**先征得用户同意再代做**；`who:user`（拿 Zotero key、开 Zotero/Obsidian）按 [references/setup.md](references/setup.md) 引导。这一步是下面「运行前置」与工作流阶段 0 闸门的确定性前置；有 `blocking` 未清即停。

## 运行前置（desktop-required 模式）
本 skill 需要 **Zotero 桌面端在跑**（含 Better BibTeX）+ **Obsidian 在跑并打开该 vault**：
- Zotero 读（查重、取正式 citekey）走 `mcp__zotero__*`（Local API `localhost:23119`）；桌面端没开会报 `WinError 10061`。
- Obsidian 建/更笔记走 `mcp__obsidian__*`。

## 工作流（spine — 每步的机制在 workflow.md）

- **0 环境闸门** — `mcp__zotero__list_collections` + `mcp__obsidian__vault_list` 冒烟；env（`ZOTERO_API_KEY/ZOTERO_LIBRARY_ID/ZOTERO_LIBRARY_TYPE/OBSIDIAN_VAULT`）只查在否、不读值；`10-Literature`/`20-OCR` 在。任一不满足 → 停并说明。
- **1 解析&校验输入** — 从 `$ARGUMENTS` 取 PDF 路径（含空格 Windows 路径）/`--ocr`/`--dry-run`；PDF 必须 存在·文件·`.pdf`·可读·非空；算 SHA-256。
- **2 抽候选元数据** — PyMuPDF 前几页 + 文件名：title/authors(分 given/family)/year/DOI(规范化)/期刊/卷期页。不确定标记、不编造；多候选 → 停并列出。
- **3 Zotero 查重（只读）** — DOI→归一化标题→高相似→作者+年→附件哈希。`possible`/`ambiguous` → 停并请确认；已有父条目无 PDF → 仅附加。
- **4 dry-run 闸门** — `--dry-run`/脚本缺失/元数据歧义/查重不确定/env 缺/写不可用 → 只输出计划、不写。
- **5 确定性写入** — `uv run --no-project --with pyzotero --with pymupdf --with python-dotenv --python 3.12 python "${SKILL_DIR}/scripts/import_pdf.py" --pdf "..." [...]`；结构化传参、**不传 API key**；只认最后一行严格 JSON（[schema](schemas/import-result.schema.json)），非零退出/非法 JSON = 失败。
- **6 复核 + 取正式 citekey** — `mcp__zotero__get_item <item_key>` 核对元数据 + PDF 子附件；**退避轮询** `data.citationKey`（BBT 正式 key）；据此命名笔记（临时 key 不同且未人工编辑则安全改名；仍拿不到 → `status: citekey-pending`）。存量文件名 grandfather 不改。
- **7 建/更 Obsidian 笔记（A1 骨架）** — `<vault>/10-Literature/<citekey>.md`，按 [vault-schema.md](references/vault-schema.md) 用 [模板](templates/literature-note.md) 写 frontmatter+资源框+**空的 11 小节**；已存在 → 只补缺失字段、`vault_patch` 定向更新、不覆盖人工正文。
- **8 OCR（仅 `--ocr`）** — 复制(不移动)到 `20-OCR/<citekey>/`，主 md → `fulltext.md`，图片相对且验在；目标已存在比哈希不静默覆盖；更新 `ocr:` 字段与资源框链接。
- **9 双向链接** — Obsidian→Zotero 的 URI 已在笔记；Zotero→Obsidian/OCR 用 **方案 A**：提示用户手工建 Better Notes 同步并给出待粘贴路径。
- **10 终态报告** — 状态/PDF/SHA-256/title/DOI/citekey/item_key/attachment_key/note_path/ocr_path/duplicate/created/modified/skipped/warnings/errors/下一步。不回显 key。

## 完成判定
- 无重复父条目/无重复附件；PDF 是正确父条目的子附件；
- 拿到正式 citekey 或明确标 `citekey-pending`；
- `10-Literature/<citekey>.md` 建成或安全更新，frontmatter 合法、`zotero_item`/`zotero_pdf` 可点；
- 有 `--ocr` 时 `20-OCR/<citekey>/` 图片可显示、笔记 OCR 链接可达；
- 源 PDF 保留；再次执行不产生重复。

样例报告见 [examples/expected-output.md](examples/expected-output.md)。
