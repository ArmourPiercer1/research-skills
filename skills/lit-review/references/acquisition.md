# 语料接入（bring your own full text）

本仓库**不提供文献下载**。下载/全文获取由使用者自备，`lit-review` 只负责把已经到手的
PDF / Markdown 接进候选池并校验。本文是这份交接的完整契约。

## 1. 为什么要这样切

- **合规**：镜像站、代理、绕过付费墙的抓取在不同法域风险不同，不该由 skill 仓库默认提供。
- **可替换**：机构订阅、馆际互借、作者主页、预印本、你自己的脚本——链路只依赖"本地有文件"。
- **可审计**：报告里的每条引用都指向一个**真实存在、能读回正文**的本地文件；获取渠道不进证据链。

## 2. 落盘约定

| 产物 | 路径 | 谁产生 |
|------|------|--------|
| PDF | `<工作目录>/pdfs/<id>.pdf` | 你（或你的脚本） |
| Markdown 全文 | `<工作目录>/ocr/<id>/<id>.md`（同级可带 `images/`） | 你，或 `mineru-ocr` |
| 登记 | `pool.json` 的 `pdf` / `ocr` 字段 | `litpool.py setpath` / `ingest` |

`<id>` = 池内 citekey（`litpool.py list` 可见）或 DOI 规范化后的标识。两者都可，只要
`setpath` 登记过、后续引用用同一个 id。

```bash
# 文件名与 id 不一致时显式登记
rs run lit-review scripts/litpool.py setpath --pool "<wd>/pool.json" \
  --id vaswani2017 --status acquired --pdf "<wd>/pdfs/attention-is-all-you-need.pdf"

# 只有 PDF、还需要 Markdown：本地 OCR（需 MINERU_API_KEY；不要重复 OCR 已有 .md）
rs run mineru-ocr ocr.py "<wd>/pdfs/vaswani2017.pdf" --output "<wd>/ocr/vaswani2017.md"
```

## 3. 四类来源

1. **PDF（最常见）**：直接放 `pdfs/`。有文本层就不必 OCR；扫描件/双栏乱序才上 `mineru-ocr`。
2. **原生 Markdown / XML / HTML 全文**：自己转成 Markdown 放 `ocr/<id>/<id>.md`，保真度通常高于 PDF 抽取。
3. **你自己的下载器**：脚本、MCP、订阅服务都行，在仓库外运行；仓库既不内置也不检测它，
   只要最终落到约定路径。
4. **拿不到**：标 `abstract-only` 并写 `--reason paywall|no-fulltext|not-found`。它会进
   `unacquired.md`，在综述里只能出现在"覆盖局限"，**不得作为论据引用**。

## 4. 校验（fail-closed）

`litpool.py check --require-fulltext` 与 `evidence.py validate` 只看池里的路径和 sidecar：

- `acquisition=acquired` 必须伴随存在的 `pdf` 或 `ocr` 路径；
- `abstract-only` 的条目 `concepts` 必须为空（没有全文就不许有逐句证据）；
- 每条 `quote` 必须有 `locator`。

因此"用摘要冒充全文"在结构上无法通过，**与下载器是否存在无关**。

## 5. 不做什么

- 不抓取、不解析出版商页面、不管理 cookie / VPN / 代理 / Tor。
- 不判断获取渠道是否合规——那是使用者的责任；仓库只保证"你给的文件被正确地用上"。
- 不在 `run-manifest` 里记录获取渠道以外的第三方服务状态（只记 `mineru-ocr` / `wos-research`
  这两项本仓库自带的能力快照）。
