# literature-ingest — workflow reference

Detailed state machine, tool contracts, and safety rules for `/literature-ingest`. SKILL.md is the spine and points here for the mechanics. Companion: [vault-schema.md](vault-schema.md) (how the Obsidian note is shaped and written).

## Roles (who is allowed to write what)

- **Zotero writes** (create parent item, upload PDF attachment) → **only** `scripts/import_pdf.py` (Zotero Web API). Never edit `zotero.sqlite`, never touch the Zotero `storage/` dir, never hand-roll a write API call.
- **Zotero reads** (dedup verification, reading the real citekey) → `mcp__zotero__*` (Local API; needs Zotero desktop running).
- **Obsidian note create/update, OCR move & link-fix** → `mcp__obsidian__*`, following [vault-schema.md](vault-schema.md).
- The source PDF is **never moved or deleted** by the skill.

## `scripts/import_pdf.py` contract

Invoke with uv (self-contained; deps resolved on the fly), credentials from the environment only:

```powershell
uv run --no-project --with pyzotero --with pymupdf --with python-dotenv --python 3.12 `
  python "${CLAUDE_SKILL_DIR}/scripts/import_pdf.py" `
  --pdf "<abs path>" --title "<title>" --authors-json "<json>" `
  --year 2024 --doi "10.x/y" --publication "<journal>" --volume "" --issue "" --pages "" `
  --citekey "<proposed>" --sha256 "<sha256>" --vault "%OBSIDIAN_VAULT%"
```

Arguments: `--pdf` (required), `--title`, `--authors-json` (`[{"family","given"}]` or `["Last, First"]`), `--year`, `--doi`, `--publication`, `--volume`, `--issue`, `--pages`, `--citekey`, `--item-type` (default `journalArticle`), `--sha256` (hard-checked against the file), `--vault`, `--dry-run`. Reuse an existing parent with `--only-attach --parent-key <KEY>`.

- **stdout** = exactly one strict-JSON object (last line) per [schemas/import-result.schema.json](../schemas/import-result.schema.json). **stderr** = human logs. Parse only the JSON; ignore logs for decisions.
- **Exit codes:** `0` ok (incl. dry-run) · `1` unexpected · `2` input/validation · `3` missing credentials · `4` Zotero API failure. Any non-zero, or unparseable JSON, = failure → stop.
- The script also does its own Web-API dedup (DOI / normalized title) and skips re-uploading a PDF whose MD5 already hangs off the parent — so it is safe to re-run (idempotent).

## Phases

### 0 · Environment gate
Confirm, without printing secret values:
- `mcp__zotero__list_collections` returns (Zotero desktop + Local API up). If it errors (`WinError 10061`), **stop** and ask the user to open Zotero (with Better BibTeX). This skill runs in the **desktop-required** mode so it can read the real BBT citekey.
- Obsidian MCP responds (`mcp__obsidian__vault_list` on root).
- Env vars *present* (existence only): `ZOTERO_API_KEY`, `ZOTERO_LIBRARY_ID`, `ZOTERO_LIBRARY_TYPE`, `OBSIDIAN_VAULT`. Report only which are missing, never other values.
- Vault has `10-Literature/` and `20-OCR/`.

### 1 · Parse & validate input
From `$ARGUMENTS`: the PDF path (handle spaces / Windows paths), optional `--ocr "<folder>"`, optional `--dry-run`. If no PDF path, ask for it. Validate the PDF: exists · is a regular file · `.pdf` · readable · non-zero. Compute SHA-256 (used for audit + idempotency; also passed to the script as `--sha256`).

### 2 · Extract candidate metadata
From the PDF (PyMuPDF, first pages) + filename: title, authors (split given/family), year, DOI, journal/conference, volume, issue, pages/article-no. Rules: prefer and **normalize** DOI; trim title whitespace/newlines; mark anything uncertain as `uncertain`; **never fabricate** a missing field. Multiple candidate DOIs/titles → stop and show them.

### 3 · Zotero dedup (MCP, read-only)
Search order: exact DOI → normalized title → high-similarity title → author+year → attachment hash/filename (where available). Decision table:

| Result | Action |
|---|---|
| `no_duplicate` | proceed to create |
| `exact_duplicate` (parent + same PDF) | reuse; create nothing, upload nothing |
| parent exists, no PDF | reuse parent, `--only-attach --parent-key` |
| `possible_duplicate` | **stop**, ask the user to confirm |
| `ambiguous` (several matches) | **stop**, list candidates; do not auto-merge |

### 4 · Dry-run gate
Force a plan-only run (no writes) if ANY of: `--dry-run` · script missing · metadata ambiguous · dedup uncertain · env incomplete · write capability unavailable. Dry-run output: PDF · SHA-256 · candidate metadata · dedup result · Zotero changes that *would* happen · Obsidian file that *would* be written · OCR target · writes that will NOT run · questions needing confirmation.

### 5 · Deterministic write (`import_pdf.py`)
Only when all checks pass and not a dry-run. Pass metadata as structured args (never the API key). Capture exit code + stdout; accept only the final strict-JSON line. Validate it against the schema: `success` boolean; `item_key` present on create/match; `attachment_key` present when the PDF attached; `citekey` non-empty; `errors` an array; `note_path` inside `OBSIDIAN_VAULT`. On failure, stop — never guess an item key from logs.

### 6 · Re-query & resolve the real citekey
Re-query the parent with `mcp__zotero__get_item <item_key>` and verify: title/authors/year/DOI match, the PDF is a child attachment, `attachment_key` exists. Then read the authoritative Better BibTeX key from **`data.citationKey`**. BBT assignment can lag a Web-API create (sync + BBT indexing), so **poll with backoff** a few times. Naming rule:
- Got the real key → name the note `<citationKey>.md`.
- Real key differs from the script's temporary key and the note isn't human-edited yet → safely rename (don't leave two files).
- Still unresolved after retries → use the temporary key, set `status: citekey-pending`, and note it for a later rename. Never let temp ≠ real produce two notes.
- **Grandfathering:** an existing note already named with an older citekey (e.g. `poplau2003Multigrid` vs BBT's current `poplauMultigridAlgorithmsFast2003`) is **not** renamed — filenames already in the system are stable IDs.

### 7 · Create / update the Obsidian note — **A1 skeleton only**
Target `<vault>/10-Literature/<citekey>.md`, built from [templates/literature-note.md](../templates/literature-note.md) per [vault-schema.md](vault-schema.md). Fill: frontmatter (real metadata + `zotero_item`/`zotero_pdf` URIs + `source_pdf_sha256`), the title, the `> [!info] 文献资源` callout. **Leave the 11 analytical sections empty** — the skill does not read the paper or write summaries; that is the human's job. Update rules for an existing note: fill only missing frontmatter fields, update the callout idempotently, **never overwrite human prose, never null-out a non-empty field.** Use targeted `vault_patch` (frontmatter / heading), not a whole-file `vault_write`, when updating.

### 8 · OCR (only with `--ocr`)
**Copy (never move)** the OCR folder to `20-OCR/<citekey>/`. Normalize the main markdown to `fulltext.md`; keep `images/`; ensure image links are relative and every referenced image exists (MinerU already emits `![](images/<sha>.jpg)`). If the target already exists, compare hashes — **never silently overwrite.** Then set frontmatter `ocr: "20-OCR/<citekey>/fulltext.md"` and add `> - OCR 全文：[[20-OCR/<citekey>/fulltext|OCR 全文]]` to the callout (idempotent). If the main markdown can't be identified uniquely, stop and list candidates.

### 9 · Bidirectional links
- **Obsidian → Zotero**: the `zotero://select` / `zotero://open-pdf` URIs are already in the callout + frontmatter.
- **Zotero → Obsidian / OCR**: writing the Obsidian/OCR paths back into the Zotero child note needs a Zotero write, which the read-only MCP can't do. Use **Scheme A**: tell the user to create the Better Notes sync manually (once), and surface the exact paths to paste. (Writing back the child note can be a later `import_pdf.py` extension.)

### 10 · Final report
Status (success / dry-run / skipped / needs-confirmation / failed) · PDF · SHA-256 · title · DOI · citekey · item_key · attachment_key · note_path · ocr_path · duplicate? · created · modified · skipped · warnings · errors · suggested next step. Never print the API key.

## Idempotency & safety invariants
1. Never edit `zotero.sqlite` or the Zotero storage dir.
2. Never move/delete the source PDF before everything verifies.
3. No duplicate parent for the same DOI; no duplicate upload of the same PDF (MD5).
4. Never overwrite human-written note bodies; never null a non-empty field.
5. Never rename a Better Notes sync file.
6. API key only from the environment; never in logs, Markdown, JSON, git, or argv.
7. Copy-then-verify before archiving anything; default deny on destructive ops.
8. Surface uncertainty to the user; don't guess.
9. Re-running the same input yields the same result (no duplicate items or links).
