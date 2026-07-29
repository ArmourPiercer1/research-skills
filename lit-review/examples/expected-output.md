# 示例：一次 standard 模式的走查

> 说明：下方论文为**示例数据**（用于展示产物形态），真实运行时全部来自实际检索。主题：**图神经网络中的过平滑（over-smoothing in GNNs）**。

## 工作目录
```
lit-review/                            # 工作区下唯一的共享目录
└── gnn-oversmoothing/                 # 本次调研项目 <主题slug>（多项目时并列多个）
    ├── pool.json          # 候选池（唯一真相源）
    ├── pdfs/              # scansci-pdf 下载的 PDF
    ├── ocr/               # paper-fetch 结构化全文 / mineru-ocr 转出的 Markdown
    ├── extract/           # 每篇抽取 sidecar <id>.json（子代理写、litpool ingest 归约）
    ├── matrix.md          # 概念矩阵（litpool matrix）
    ├── reading-list.md    # 注释书目（litpool readinglist）
    ├── unacquired.md      # 纳入但未获取（litpool unacquired）
    └── review.md          # 最终综述
```

## 阶段 0 · 协议
```powershell
uv run --no-project python "$env:CLAUDE_SKILL_DIR/scripts/litpool.py" init `
  --pool lit-review/gnn-oversmoothing/pool.json --topic "GNN 过平滑" `
  --protocol-json '{"question":"GNN 层数加深为何性能下降、如何缓解？","sub_questions":["过平滑的定义与度量","缓解方法","理论分析"],"concepts":["问题刻画","缓解机制","理论工具","实验设置"],"inclusion":["主题相关","2016年后","同行评审或高引预印本"],"budget":{"max_sources":25,"max_snowball_iterations":1,"max_queries":12},"mode":"standard"}'
```

## 阶段 1–3 · 检索 + 滚雪球后的池态
```
$ litpool.py stats
pool: 18 entries
  relevance: unscreened=0, maybe=2, included=13, excluded=3
  acquisition: pending=0, acquired=10, failed=1, abstract-only=2
  coverage per sub-question (included only):
    [1] 过平滑的定义与度量 : 4 paper(s)
    [2] 缓解方法 : 7 paper(s)
    [3] 理论分析 : 4 paper(s)
```
最后一轮滚雪球 `add` 报告 `1 new, 9 merged` → 接近**饱和**，且未超预算 → 停止扩展。

## 阶段 4–5 · 扇出获取 + 抽取 + 归约
对 13 篇 included **每篇起一个抽取子代理**（并发 4–6）：各自跑源码优先阶梯、读全文、写 `extract/<id>.json`（含 acquisition/路径/概念单元格/`summary`）——**全文只进子代理**。主控随后 `litpool.py ingest --dir extract/` 单写者归约进池，再出 `matrix.md`/`reading-list.md`/`unacquired.md`。

`unacquired.md`（1 篇付费墙 failed + 2 篇仅摘要 abstract-only，**均不可作报告引用**；节选付费墙那篇）：
```markdown
## `[@chen2020]` Measuring and Relieving Over-smoothing — Chen (2020)
- 标识: 10.5555/example-paywalled
- 状态: failed / paywall
- 手动获取建议: https://doi.org/10.5555/example-paywalled
```

## 阶段 5 · 概念矩阵（节选，`matrix.md`）
```markdown
| id | 文献 | 问题刻画 | 缓解机制 |
| --- | --- | --- | --- |
| `[@li2018]` | Li (2018) | 深层 GCN 表示收敛趋同 (§3) | 无（提出问题） (§1) |
| `[@rong2020]` | Rong (2020) | — | DropEdge 随机删边降耦合 (§4.1) |
| `[@oono2020]` | Oono (2020) | 指数级信息丢失（Dirichlet 能量→0） (定理1) | — |
```

## 阶段 6–7 · 综述节选 + 接地核验
`review.md` 节选：
```markdown
## 三、主题综合
### 3.1 过平滑的刻画
过平滑最早被形式化为深层 GCN 的表示趋同 [@li2018]，随后 [@oono2020] 从 Dirichlet
能量指数衰减角度给出理论刻画。多篇工作一致认为其根源在于反复邻域聚合 [@li2018; @oono2020]。

### 3.2 缓解机制
缓解路线可分三类：随机化（DropEdge [@rong2020]）、残差/初始连接、以及归一化。
其中随机删边与初始残差被多个独立实验支持为有效 [@rong2020; @…]。
```
接地核验通过（`--require-fulltext`：只引用了 10 篇已获取全文的文献，3 篇非全文的未被引用）：
```
$ litpool.py check --review lit-review/gnn-oversmoothing/review.md --require-fulltext
citations found: 18 (10 unique)

included but never cited (informational):
  chen2020, wang2019, zhao2021

OK: all citations resolve to included pool entries. (full text acquired for every citation)
```

综述末尾"覆盖局限"显式列出这 3 篇**未获取全文、故未引用**的相关文献：`[@chen2020]`（付费墙 failed）与两篇仅摘要（abstract-only），均见 `unacquired.md`。
