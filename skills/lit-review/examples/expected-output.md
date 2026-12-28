# 示例：一次 standard 模式的走查

> 说明：下方论文为**示例数据**（用于展示产物形态），真实运行时全部来自实际检索。主题：**图神经网络中的过平滑（over-smoothing in GNNs）**，`review_type = narrative_review`。

## 工作目录
```
lit-review/                            # 工作区下唯一的共享目录
└── gnn-oversmoothing/                 # 本次调研项目 <主题slug>（多项目时并列多个）
    ├── pool.json          # 候选池（唯一真相源，单写者）
    ├── run-manifest.json  # 可观测性：mode/review_type/skill commit/工具/gate 退出码
    ├── pdfs/  ocr/        # PDF / 结构化全文 + OCR 全文
    ├── extract/           # 每篇 v2 证据 sidecar <id>.json（抽取子代理写）
    ├── evidence/
    │   └── evidence-ledger.jsonl      # 扁平证据账本（litpool ingest 吐出）
    ├── synthesis/
    │   ├── claim-ledger.json          # 论点账本（强度校准 + 三通道）
    │   └── review-dossier.json        # 写作者的唯一输入
    ├── drafts/review-v1.md            # 写作子代理产（带 @claim 标记）
    ├── audit/audit.json               # 审计裁决（gate 写）
    ├── matrix.md  reading-list.md  unacquired.md
    └── review.md          # 最终综述（过闸后 strip 生成，无标记）
```

## 阶段 0 · 协议 + 类型 + manifest
```powershell
uv run --no-project python "$env:SKILL_DIR/scripts/litpool.py" init `
  --pool lit-review/gnn-oversmoothing/pool.json --topic "GNN 过平滑" `
  --protocol-json '{"question":"GNN 层数加深为何性能下降、如何缓解？","sub_questions":["过平滑的定义与度量","缓解方法","理论分析"],"concepts":["问题刻画","缓解机制","理论工具"],"review_type":"narrative_review","purpose":"为课题引言梳理研究现状","audience":["课题组"],"claim_scope":{"allowed":["文献事实"],"disallowed":["无证据的最优性声明"]},"mode":"standard","budget":{"max_sources":25}}'
uv run --no-project python "$env:SKILL_DIR/scripts/litpool.py" manifest --pool lit-review/gnn-oversmoothing/pool.json --init --json '{"mode":"standard","tool_availability":{"mineru-ocr":{"status":"unknown"}}}'
```

## 阶段 1–3 · 检索 + 滚雪球后的池态
```
$ litpool.py stats
pool: 18 entries
  relevance: unscreened=0, maybe=2, included=13, excluded=3
  acquisition: pending=0, acquired=10, failed=1, abstract-only=2
```
最后一轮滚雪球 `add` 报告 `1 new, 9 merged` → 接近**饱和**，未超预算 → 停止扩展。

## 阶段 4–5 · 本地语料接入 + v2 抽取 + 校验 + 归约
用户已把 13 篇 PDF/Markdown 放进 `pdfs/`、`ocr/`（本仓库不下载，见 `references/acquisition.md`）。对 13 篇 included **每篇起一个抽取子代理**（并发 4–6，契约来自 `evidence-extraction`）：各自读本地全文、写 `extract/<id>.json`（v2：每概念列**多条**证据单元 `{claim, claim_type, directness, assumptions, limitations, quote, locator}` + `summary`）——**全文只进子代理**。主控归约：
```
$ evidence.py validate --dir extract/ --concepts "问题刻画;缓解机制;理论工具"   # fail-closed 闸
validated 13 sidecar(s): 13 ok, 0 with errors
$ litpool.py ingest --dir extract/
ingested 13 sidecar(s): 13 applied ...
wrote .../evidence/evidence-ledger.jsonl (27 evidence unit(s))
```
`unacquired.md`（1 篇付费墙 failed + 2 篇仅摘要 abstract-only，**均不可作报告引用**）由 `litpool.py unacquired` 收口。

## 阶段 6 · 综合（claim-ledger + dossier）
综合子代理读 `evidence-ledger.jsonl` → `claim-ledger.json`（节选）：
```json
{"claims":[
  {"claim_id":"C-01","statement":"过平滑源于反复邻域聚合导致表示趋同","strength":"strong",
   "supporting_evidence":["E-li2018-01","E-oono2020-01"],"scope":"深层 GCN","uncertainty":""},
  {"claim_id":"C-02","statement":"随机删边(DropEdge)可缓解过平滑","strength":"moderate",
   "supporting_evidence":["E-rong2020-01"],"qualifying_evidence":["E-rong2020-02"],
   "scope":"节点分类、同配图","uncertainty":"异配图上证据不足"}
]}
```
闸：`synth.py check ...` 通过（C-01 有 2 篇 direct 独立证据 → strong 合法；C-02 单源 → 只能 moderate）。`synth.py dossier ...` 装配 `review-dossier.json`。

## 阶段 7 · 写作 → 独立审计 → 打包
写作子代理只读 dossier 写 `drafts/review-v1.md`（承证句尾带 `<!-- @claim C-01 @strength strong -->`）。独立审计子代理写 `audit/claim-evidence-audit.json`；主控跑硬闸：
```
$ audit.py gate --draft drafts/review-v1.md --claims synthesis/claim-ledger.json `
    --ledger evidence/evidence-ledger.jsonl --pool pool.json --subagent audit/claim-evidence-audit.json
audit: PASS — high=0 medium=0 low=0
$ audit.py strip --draft drafts/review-v2.md --audit audit/audit.json --out review.md   # 过闸才出干净成品
$ litpool.py manifest --finalize --gate "audit.gate:0"
```

若草稿里写了"DropEdge **显著优于**所有方法"却只有单源 moderate 证据，`gate` 会报 `comparative-unaudited` + `unsupported-strong-claim`（high）→ **非零退出、挡停**，退回写作子代理据 violation 列表改一次。

`review.md` 节选（每条论断挂强度、逐概念横读）：
```markdown
## 三、主题综合
### 3.1 过平滑的刻画
过平滑最早被形式化为深层 GCN 的表示趋同 [@li2018]，[@oono2020] 进一步从 Dirichlet
能量指数衰减角度给出理论刻画；多篇独立工作一致认为其根源在反复邻域聚合 [@li2018; @oono2020]。
### 3.2 缓解机制
随机删边(DropEdge)被报告可缓解过平滑 [@rong2020]（**证据中等**：主要来自节点分类、同配图，异配图上证据不足）。
```
末尾"覆盖局限"显式列出 3 篇**未获取全文、故未引用**的相关文献（1 付费墙 + 2 仅摘要，见 `unacquired.md`）+ 独立性未验证 caveat。
