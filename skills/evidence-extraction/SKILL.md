---
name: evidence-extraction
description: 把一篇已获取全文的论文，抽成结构化的证据账本单元（每概念列多条 {claim, claim_type, directness, setting, assumptions, limitations, quote, locator}）+ 一段全文级 summary，写进 <工作目录>/extract/<id>.json（v2 sidecar）。是 lit-review 阶段 4–5 的"每篇一个子代理"扇出单元，也可被任何需要"全文→可校准证据"的编排复用。Use when extracting evidence from paper full text for a literature review, or when lit-review fans out per-paper extraction. 全文由使用者自备（本仓库不含下载器）；PDF→Markdown → mineru-ocr；把证据组织成论点 → 交给 literature-synthesis。
license: MITNC-1.0
---

# evidence-extraction

> **路径约定（跨 agent）**：`${SKILL_DIR}` = 本 `SKILL.md` 所在目录；`${SKILLS_ROOT}` = 所有 skill 的公共安装根（即 `${SKILL_DIR}/..`）。已配置依赖根时优先用 `rs run <skill> <script>`；文中的 `uv run --no-project` 是零配置兜底。直接调用脚本时请把这两个占位符替换为实际绝对路径（或先 export），不要硬编码 `~/.claude`。

把**一篇已获取全文**的论文，蒸馏成**结构化证据单元**——不是"一个概念一句话"，而是每个概念列下**多条带类型、带直接性、带适用范围与假设/局限**的证据。这一步是整条质量链的接地层：下游的强度校准、范围保留、独立审计全都建立在这些字段上；把它们压成一句无条件 claim，后面再想补就补不回来了。

本 skill 主要以**每篇一个子代理**的形态被 lit-review 阶段 4–5 扇出（契约见 [references/extraction-subagent.md](references/extraction-subagent.md)）；也可独立调用其校验器给任意 `extract/` 目录把关。

## 三个交付物

1. **v2 证据 sidecar** `<工作目录>/extract/<id>.json`——每概念列一个**证据单元列表**，字段契约见 [schemas/evidence.schema.json](schemas/evidence.schema.json)。
2. **全文级 summary**——~3–6 句，供主控整体把握该文（避免只看碎片单元格被误导）。
3. **emergent_findings**——协议概念列之外发现的重要维度（**不擅自加列**，交主控在反思阶段统一决定）。

## 上下文防火墙（与 lit-review 一致的硬约束）

全文只进抽取子代理自己的上下文、磁盘（`<工作目录>/ocr/`）与 sidecar；**绝不经返回值回流主控**。sidecar 里的 `quote` 是 **≤1–2 句 verbatim 锚点**，不是长段落。主控靠 `litpool.py ingest` 从 sidecar 落库、从不读全文；`matrix.md` 只渲染 claim+locator。子代理只回主控一行状态。

## 接地铁律

- **源码优先，PDF 才 OCR**：能拿结构化全文（XML/HTML）就用它、不 OCR；只有落到 PDF 才 OCR。
- **OCR 能力由主控注入、子代理不自检**：PDF 兜底 OCR 认主控注入的 `mineru_capability`（阶段 -1 的 mineru preflight 快照：`status` + `runtime.resolved_command_prefix`）——子代理**不自跑 preflight、不探 `MINERU_API_KEY`、不读 `.env`、不枚举 Python**；只有"云端无 key **且** 无本地运行时"才由注入的 `status=unavailable` 表达，并走预定 fallback（结构化全文/PDF 文本层 → abstract-only）。本机已装 OCR 模型时 `capabilities.ocr` 仍为 `true`，OCR 调用沿用默认 `--backend auto` 即可。
- **诚实获取**：拿不到全文就如实标 `abstract-only|failed`，**绝不用摘要冒充全文**——这类条目 `concepts` 与 `summary` 留空。
- **全文接地**：只从**已获取全文**抽证据；查无此据就留空该概念列、**不虚构**。
- **只对协议既有概念列抽取**（保证跨篇同列可横读）；协议外维度写进 `emergent_findings`。

## 证据单元的字段（为什么这么细）

每条证据单元至少 `{claim, claim_type, directness}`，并尽量补 `setting / assumptions / limitations / result / quote / locator / extractor_confidence`：

- **`claim_type`**（9 类，见 [references/claim-types.md](references/claim-types.md)）：区分理论/实证/方法/基准/案例/综述转述/作者观点/二手引文/项目观察——决定这条证据**能不能单独支撑一个强结论**（二手引文、作者观点、综述转述都**不能**）。
- **`directness`**（direct→background_only）：这条证据**多直接**回答该概念/子问题。间接证据（transfer/analogy）不能单独撑强结论。
- **`assumptions` / `setting` / `limitations`**：把结论的**适用条件**留住——理论结果尤其必须带假设，否则下游极易把"某条件下成立"综合成"普遍成立"（正是 §15 里"单步复杂度→总体复杂度""维数稳健"那类过泛的根因）。
- **同一概念可有多条证据单元**：正反并存、条件不同、来自不同实验时，**分别记录**，不要合并成一句。

## 校验（fail-closed 闸）

抽取子代理写完后、`litpool.py ingest` 归约前，主控跑：

```powershell
uv run --no-project python "${SKILLS_ROOT}/evidence-extraction/scripts/evidence.py" validate --dir "<工作目录>/extract" --concepts "<协议概念列;分号分隔>"
```

强制：schema_version=2、id/acquisition 合法、每单元 claim/claim_type/directness 齐、`theoretical⇒assumptions`、`acquired⇒locator`、`abstract-only/failed⇒concepts 空`、**无自增概念列**（`--concepts` 给定时）、quote 过长告警。**任一错误非零退出——不通过就别 ingest**。
