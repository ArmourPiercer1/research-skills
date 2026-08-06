# 内部语言泄漏（publication-surface）

> Fast Track（计划文档 §4.1 规则 1）。黑名单同时写死在 `scripts/readability.py` 的 `SURFACE_BLACKLIST_STRONG/WEAK` 与 `prose-editor/references/publication-surface.md`——**改一处必改另一处**。

## 为什么要有这条检查

质量链的中间产物（text-plan / message-map / dossier / claim ledger）是**机器契约**，字段名不是人话。draft 里模板写作指引块会**合法地**包含 `dossier`、`message-map` 等词（那是写给 writer 看的），因此黑名单**只对 strip 后的最终 `review.md` 跑**（`readability.py surface --review`）——"人类拿到的是不是干净成品"只有 strip 之后才可判。

## 黑名单两档

| 档位 | 词 | 严重度 |
| --- | --- | --- |
| STRONG（内部 schema 机制） | `claim_id` / `dossier` / `warrant` / `warrants` / `reader_question` / `citation_budget` / `sota_evidence_class` / `fragmented_evidence` / `@claim` / `@strength` / `message-map` / `message_map` / `text-plan` / `text_plan` / `machine audit view` / `机器审计视图` | **high（fail-closed）** |
| WEAK（模板措辞残留） | `不再重复` / `第二组织轴线` | medium（alert） |

**为什么强词 high**：内部 schema 术语泄漏是"不可发布面"问题；且这些词在 v1/v2 draft 里本来就存在（写作指引），只有 strip 后出现才算真泄漏。**为什么 `不再重复` 降 medium**：它语义最弱、可能是人类正常措辞（如"正文不再重复逐篇罗列"），误伤成本大于收益。

## 误报防护（三条）

1. **只对 strip 后 review.md 跑**：`surface` 子命令显式收 `--review`（不是 `--draft`）；strip 是前置（`audit.py strip --readability`）。
2. **写作指引块整体成组豁免**：`scan_surface` 先抹掉以 `**写作指引` 开头的块（`_strip_writing_guide`），整块不参与黑名单扫描；残留由独立的 `surface-writing-guide-residue`（high）抓。draft 里这些词合法 → 不会对 draft 误报。
3. **附录区豁免**：S1 黑名单与 S5 表宽只查正文区（`## 附录` 之前）；附录 B 是模板明示的机器审计视图（claim_id/locator/strength 完整版），豁免避免误报。附录 A（未获取清单）同样豁免。

## 检查项

| 项 | 判定 | 严重度 |
| --- | --- | --- |
| S1 黑名单词 | 强词或弱词命中正文区 | 强 high / 弱 medium |
| S2 残留 @claim marker | `MARKER_RE` 命中 >0 | high |
| S3 写作指引块残留 | `**写作指引` … 块存在 | high |
| S4 标题跳级 | 跨节 H2→H4 | medium |
| S5 宽表 | 表头列 >6 | medium |
| S6 决策摘要缺失 | decision/SOTA 且前 1600 字符无摘要模式 | high |

> S4/S5 是 alert（strip 后修复代价高、深层问题已由 gate 的 heading-skip/wide-table 覆盖一部分）；S1/S2/S3/S6 是 fail-closed——任一 high 即 `surface-check.json` status=fail，发布面不干净。
