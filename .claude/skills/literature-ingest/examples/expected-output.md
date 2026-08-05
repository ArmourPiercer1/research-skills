# Expected output — sample runs

Two illustrative `/literature-ingest` runs. The final report is human-facing prose; the JSON shown is what `import_pdf.py` prints on stdout (the skill consumes it, then reports).

---

## A. Dry-run — `/literature-ingest "D:\ResearchLibrary\Inbox\paper.pdf" --dry-run`

`import_pdf.py --dry-run` stdout:
```json
{"success": true, "duplicate": false, "citekey": "poplau2003Multigrid",
 "item_key": null, "attachment_key": null,
 "note_path": "D:/ResearchLibrary/ObsidianVault/10-Literature/poplau2003Multigrid.md",
 "errors": [], "warnings": ["no citekey provided; generated temporary key 'poplau2003Multigrid' (final = Zotero/BBT value)"],
 "dry_run": true, "sha256": "f03d2816...903338",
 "planned": {"would_create_parent": true, "would_attach_pdf": true, "item_type": "report",
   "title": "Multigrid Algorithms for the Fast Calculation of Space-Charge Effects in Accelerator Design",
   "doi": "", "year": "2003", "authors": [{"family": "Pöplau", "given": "G."}], "pdf_md5": "…"}}
```

Skill report:
```
状态：DRY-RUN（未写入任何内容）
PDF        : D:\ResearchLibrary\Inbox\paper.pdf  (sha256 f03d2816…)
title      : Multigrid Algorithms for the Fast Calculation of Space-Charge Effects…
DOI        : (none found)
查重        : no_duplicate
将创建       : Zotero report 父条目 + PDF 子附件
将写入       : 10-Literature/poplau2003Multigrid.md (骨架)  ·  citekey 待 BBT 正式生成
OCR        : 未提供 --ocr
下一步       : 去掉 --dry-run 执行真实入库
```

---

## B. Real run — `/literature-ingest "D:\ResearchLibrary\Inbox\paper.pdf" --ocr "D:\ResearchLibrary\OCR-Inbox\paper"`

`import_pdf.py` stdout:
```json
{"success": true, "duplicate": false, "citekey": "poplau2003Multigrid",
 "item_key": "EM6GXJBS", "attachment_key": "H9W52Q9K",
 "note_path": "D:/ResearchLibrary/ObsidianVault/10-Literature/poplau2003Multigrid.md",
 "errors": [], "warnings": [], "dry_run": false, "sha256": "f03d2816...903338"}
```

After the write, the skill re-queries `mcp__zotero__get_item EM6GXJBS`, reads `data.citationKey = "poplauMultigridAlgorithmsFast2003"`, names the note accordingly, then reports:

```
状态：成功
PDF            : D:\ResearchLibrary\Inbox\paper.pdf  (保留，未移动)
SHA-256        : f03d2816…903338
title          : Multigrid Algorithms for the Fast Calculation of Space-Charge Effects…
DOI            : (none)
citekey        : poplauMultigridAlgorithmsFast2003   (Better BibTeX 正式值)
Zotero 父条目    : EM6GXJBS   → zotero://select/library/items/EM6GXJBS
Zotero PDF     : H9W52Q9K   → zotero://open-pdf/library/items/H9W52Q9K
Obsidian 笔记   : 10-Literature/poplauMultigridAlgorithmsFast2003.md   (新建，骨架)
OCR            : 20-OCR/poplauMultigridAlgorithmsFast2003/fulltext.md  (+ images/，35 张已验证)
duplicate      : 否
created        : Zotero 父条目、PDF 附件、Obsidian 笔记、OCR 目录
modified       : —
skipped        : —
warnings       : —
下一步          : 在 Zotero 用 Better Notes 手工建同步（方案 A）；OCR/笔记路径已列出可粘贴；
                 分析小节留空，待人工精读填写。
```

> Re-running the exact same command reuses the parent (`duplicate: true`), skips the re-upload (identical MD5), and only patches missing note fields — no duplicates.
