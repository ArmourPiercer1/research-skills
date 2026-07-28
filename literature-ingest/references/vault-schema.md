# Vault schema & organizing paradigm (inlined from `obsidian-vault`)

This file is `literature-ingest`'s **authoritative spec** for how a literature note looks and how it is written into the Obsidian vault. The `/literature-ingest` workflow (SKILL.md, phase 7) builds the note skeleton by following this file. It is inlined (not delegated) so the skill is self-contained.

> Source of truth for the paradigm: the `obsidian-vault` skill. Keep this file aligned with it; the golden reference note in the live vault is `10-Literature/poplau2003Multigrid.md`.

---

## 1. The organizing paradigm (why the vault is shaped this way)

The vault is a **queryable knowledge base**, not a folder of loose documents. Five rules follow, and phase 7 must honor all of them:

1. **Location = type.** A note's *kind* is declared by its numbered folder, not by prose. A literature note lives in `10-Literature/`; a concept lives in `30-Concepts/`. Put the note in the right folder and it simply *is* that type.
2. **Note = document + data row.** The YAML frontmatter is a machine-readable record (Dataview and agents query it); the body is the human document. One file serves both readers — so the frontmatter must be **valid YAML** and complete.
3. **citekey is the one key.** A paper's Better BibTeX citekey names the note file, the OCR folder, and ties Zotero ↔ Obsidian ↔ OCR together. It never changes on a whim (see grandfathering in SKILL.md phase 6).
4. **Concepts are first-class.** Recurring ideas get their own `30-Concepts/` note; literature notes point at them from `## 相关概念`. Knowledge accumulates on concept nodes, not inside each paper's silo.
5. **Aggregation is emergent, edits are non-destructive.** Never hand-maintain index pages — dashboards are live Dataview queries and the graph forms from `[[wikilinks]]` + backlinks. When updating an existing note, **only fill gaps; never overwrite human-written prose, never null-out a non-empty field.**

## 2. Folder map (Johnny-Decimal)

| Folder | Purpose | Naming |
|---|---|---|
| `00-Dashboard/` | Dataview overview pages | descriptive |
| `10-Literature/` | Literature notes (core) | **citekey** (`poplau2003Multigrid`) |
| `11-Zotero-Notes/` | Better Notes-synced Zotero child notes | `Zotero阅读记录-<noteItemKey>` |
| `20-OCR/` | OCR full text, one subfolder per paper | `<citekey>/fulltext.md` (+ `images/`) |
| `30-Concepts/` | Concept / knowledge notes | concept name (Title Case) |
| `40-Projects/` | Project notes | project name |
| `90-Templates/` | Templater templates | descriptive |

Paths passed to the `obsidian` MCP are **vault-relative** (e.g. `10-Literature/poplau2003Multigrid.md`).

## 3. Literature note — frontmatter schema

Filename = `10-Literature/<citekey>.md`. Frontmatter must be **valid YAML** (quote every `zotero://…` URI and the title; do NOT put a Markdown `[label](url)` inside a field — that is what corrupted the `hesam…` note):

```yaml
---
type: literature
title: "<full paper title>"
authors:
  - "Family, Given"          # one string per author, "Last, First"
year: 2024
citekey: <citekey>
doi: "10.xxxx/xxxxx"          # "" if none
zotero_item: "zotero://select/library/items/<parent_item_key>"
zotero_pdf: "zotero://open-pdf/library/items/<attachment_key>"
zotero_note: ""              # e.g. "[[11-Zotero-Notes/Zotero阅读记录-<noteKey>]]" once Better Notes sync exists
pdf_workspace: ""
ocr: ""                      # "20-OCR/<citekey>/fulltext.md" once OCR is attached
source_pdf_sha256: "<sha256>"
status: unread               # unread | reading | read
rating:                      # empty | 1-5
tags:
  - literature
---
```

Field rules:
- `zotero_item` uses the **parent item key** (`zotero://select/…`); `zotero_pdf` uses the **attachment key** (`zotero://open-pdf/…`). These are three different keys: citekey ≠ parent key ≠ attachment key.
- Never invent values. Unknown → leave `""` / empty, don't guess.

## 4. Literature note — body template (A1: skeleton only)

Under the **A1 (skeleton-only)** decision, phase 7 writes the headings but **leaves the 11 analytical sections empty** — reading/summarizing is the human's job. Only the title, the resource callout, and (later) the OCR link are filled by the skill.

```markdown
# <title>

> [!info] 文献资源
> - [在 Zotero 中定位文献](zotero://select/library/items/<parent_item_key>)
> - [在 Zotero 中打开 PDF](zotero://open-pdf/library/items/<attachment_key>)
> - Zotero 阅读记录：<[[11-Zotero-Notes/…]] if known, else leave blank>
> - OCR 全文：<[[20-OCR/<citekey>/fulltext|OCR 全文]] if OCR attached, else 尚未生成>

## 一句话总结
## 研究问题
## 方法与模型
## 核心结论
## 关键公式与数据
## 实验或仿真条件
## 对当前研究的价值
## 存在的问题
## 待验证内容
## 相关概念
## 相关文献
```

- Keep the Chinese headings verbatim — dashboards/templates and note consistency depend on them.
- `## 相关概念` / `## 相关文献` are where `[[wikilinks]]` go (to `30-Concepts/…` and other `10-Literature/…`).
- Cross-folder links use the full vault-relative path + alias: `[[20-OCR/<citekey>/fulltext|OCR 全文]]`.

## 5. How to write it via the `obsidian` MCP (self-contained; no filesystem)

Prefer these tools over `Read`/`find`/`grep` — they return frontmatter/tags/links/backlinks in one call and take vault-relative paths. (Obsidian must be running with the vault open; empty results usually mean the app is closed.)

| Need | Tool |
|---|---|
| Check a note / folder exists, list it | `vault_list`, `vault_read` |
| See a note's headings + frontmatter keys before a targeted edit | `vault_get_document_map` |
| **Create** a new note (whole file) | `vault_write` |
| **Patch** one frontmatter field | `vault_patch` (targetType `frontmatter`) |
| **Patch** one body section (append under a heading) | `vault_patch` (targetType `heading`, e.g. target `相关概念`, operation `append`) |
| Move / rename (keeps links intact) | `vault_move` |
| Query notes by frontmatter/tag/path | `search_query` (JsonLogic) |

### Create vs. update (idempotent, non-destructive)
- **New note** → `vault_write` the full skeleton (§3 + §4).
- **Existing note** → do NOT `vault_write` over it. Read it first (`vault_read`), then:
  - fill only **missing** frontmatter fields via `vault_patch` (targetType `frontmatter`); never replace a non-empty value with empty;
  - update the resource callout / `ocr:` idempotently (check the link isn't already present);
  - never touch the human-written body sections.
- **Repairing a broken-YAML note** (like `hesam…`): rebuild the frontmatter block from authoritative Zotero metadata (via `mcp__zotero__get_item`), preserve any existing body prose, keep the filename.
